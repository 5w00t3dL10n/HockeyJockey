import { useCallback, useEffect, useRef, useState } from 'react';
import { AlertCircle, X } from 'lucide-react';
import { GoalFlowModal } from './components/GoalFlowModal.tsx';
import { MatchView } from './components/MatchView.tsx';
import {
  PenaltyFlowModal,
  type ModalKeyboardHandle,
} from './components/PenaltyFlowModal.tsx';
import { SetupView } from './components/SetupView.tsx';
import { TopBar } from './components/TopBar.tsx';
import { useKeyboardShortcuts } from './hooks/useKeyboardShortcuts.ts';
import { audioController } from './services/audioController.ts';
import { syncEmbeddedMediaArchive } from './services/localAudioStorage.ts';
import {
  ensureConsistentLoopbackOrigin,
  getStoredSpotifyAuth,
  getValidSpotifyAccessToken,
  handleSpotifyCallback,
  logoutSpotify,
  startSpotifyLogin,
} from './services/spotifyAuth.ts';
import { spotifyPlayerService } from './services/spotifyPlayer.ts';
import { ttsService } from './services/ttsService.ts';
import { useAppStore } from './store/useAppStore.ts';
import type {
  AppMode,
  AudioStateSnapshot,
  SoundPad,
  TrackCue,
} from './types/models.ts';

type ActiveModal =
  | { type: 'penalty'; teamId: 'home' | 'away' }
  | { type: 'goal'; teamId: 'home' | 'away' }
  | null;

export function App() {
  const [mode, setMode] = useState<AppMode>('match');
  const [activeModal, setActiveModal] = useState<ActiveModal>(null);
  const [audioState, setAudioState] = useState<AudioStateSnapshot>(() =>
    audioController.getState(),
  );
  const [isSpotifyAuthenticated, setIsSpotifyAuthenticated] = useState<boolean>(
    () => getStoredSpotifyAuth() !== null,
  );
  const [bannerMessage, setBannerMessage] = useState<string | null>(null);

  const teams = useAppStore((s) => s.teams);
  const soundPads = useAppStore((s) => s.soundPads);
  const settings = useAppStore((s) => s.settings);
  const savedRosters = useAppStore((s) => s.savedRosters);
  const matchProfiles = useAppStore((s) => s.matchProfiles);
  const activeProfileId = useAppStore((s) => s.activeProfileId);
  const advancePadRotation = useAppStore((s) => s.advancePadRotation);
  const updateSettings = useAppStore((s) => s.updateSettings);
  const loadRosterFromLibrary = useAppStore((s) => s.loadRosterFromLibrary);
  const activateMatchProfile = useAppStore((s) => s.activateMatchProfile);
  const upsertPlayer = useAppStore((s) => s.upsertPlayer);

  const modalRef = useRef<ModalKeyboardHandle | null>(null);
  const oauthHandledRef = useRef(false);

  const connectSpotifySdk = useCallback(async () => {
    const currentSettings = useAppStore.getState().settings;
    const clientId = currentSettings.spotifyClientId;
    const token = await getValidSpotifyAccessToken(clientId);
    if (!token) {
      setIsSpotifyAuthenticated(false);
      audioController.setSimulatedMode();
      return;
    }

    setIsSpotifyAuthenticated(true);
    const connected = await spotifyPlayerService.connect(
      clientId,
      audioController.getState().volume,
      {
        targetMode: currentSettings.spotifyTargetMode,
        preferredDeviceId: currentSettings.spotifyPreferredDeviceId,
        preferredDeviceName: currentSettings.spotifyPreferredDeviceName,
      },
    );
    if (!connected) {
      audioController.setSimulatedMode(
        'Ingen aktiv Spotify-spelare – Simulerat Läge',
      );
      setBannerMessage(
        spotifyPlayerService.getLastError() ||
          'Ingen aktiv Spotify-spelare hittades. Öppna Spotify-appen på datorn eller mobilen (eller aktivera Widevine DRM i webbläsaren) och klicka på Återanslut Spotify.',
      );
    }
  }, []);

  useEffect(() => {
    let active = true;
    void ttsService.checkStatus();
    void syncEmbeddedMediaArchive().then((items) => {
      if (active) {
        useAppStore.getState().importEmbeddedMediaArchive(items);
      }
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const unsubscribe = audioController.subscribe(setAudioState);

    spotifyPlayerService.setCallbacks({
      onReady: (deviceId, deviceName) => {
        audioController.setSpotifyConnected(deviceId, deviceName);
        setBannerMessage(null);
      },
      onNotReady: () => {
        audioController.setSimulatedMode(
          'Spotify-enhet frånkopplad – Simulerat Läge',
        );
      },
      onPlayerStateChanged: (playbackState) => {
        if (!playbackState) {
          return;
        }
        const current = playbackState.track_window.current_track;
        audioController.syncExternalPlaybackState({
          isPlaying: !playbackState.paused,
          positionMs: playbackState.position,
          currentTrack: current
            ? {
                trackUri: current.uri,
                title: current.name,
                artist: current.artists.map((a) => a.name).join(', '),
                startTimeMs: playbackState.position,
              }
            : undefined,
        });
      },
      onError: (msg) => {
        audioController.setError(msg);
        setBannerMessage(msg);
      },
    });

    if (typeof window !== 'undefined' && !oauthHandledRef.current) {
      oauthHandledRef.current = true;
      const currentSettings = useAppStore.getState().settings;
      if (!ensureConsistentLoopbackOrigin(currentSettings.spotifyRedirectUri)) {
        const searchParams = new URLSearchParams(window.location.search);
        const isCallbackPath = window.location.pathname === '/callback';
        const hasOAuthCode =
          searchParams.has('code') || searchParams.has('error');

        if (isCallbackPath || hasOAuthCode) {
          void handleSpotifyCallback(
            searchParams,
            currentSettings.spotifyClientId,
            currentSettings.spotifyRedirectUri,
          )
            .then(async () => {
              setIsSpotifyAuthenticated(true);
              setBannerMessage(
                'Spotify-inloggning lyckades! Ansluter Hockey DJ Booth...',
              );
              window.history.replaceState({}, document.title, '/');
              await connectSpotifySdk();
            })
            .catch((err: unknown) => {
              const message =
                err instanceof Error
                  ? err.message
                  : 'Spotify-inloggning misslyckades.';
              setBannerMessage(message);
              window.history.replaceState({}, document.title, '/');
            });
        } else if (getStoredSpotifyAuth()) {
          void connectSpotifySdk();
        }
      }
    }

    return () => {
      unsubscribe();
    };
  }, [connectSpotifySdk]);

  const playSoundPad = useCallback(
    (pad: SoundPad | undefined) => {
      if (!pad || pad.tracks.length === 0) {
        return;
      }
      const track = advancePadRotation(pad.id);
      if (!track) {
        return;
      }
      void audioController.playAt(
        track.trackUri,
        track.startTimeMs,
        pad.volume ?? 1.0,
        undefined,
        track,
        {
          fadeWhenPlaying: settings.crossfadeEnabled,
          fadeOutMs: settings.crossfadeDurationMs,
          fadeInMs: settings.crossfadeDurationMs,
        },
      );
    },
    [
      advancePadRotation,
      settings.crossfadeEnabled,
      settings.crossfadeDurationMs,
    ],
  );

  const findPadForFlow = useCallback(
    (
      flow: 'penalty_home' | 'penalty_away' | 'goal_home' | 'goal_away',
    ): SoundPad | undefined => {
      const currentPads = useAppStore.getState().soundPads;
      return (
        currentPads.find(
          (p) => p.triggerFlow === flow && p.tracks.length > 0,
        ) ??
        currentPads.find((p) => p.category === flow && p.tracks.length > 0)
      );
    },
    [],
  );

  const handleStartPenaltyMusic = useCallback(
    (teamId: 'home' | 'away') => {
      const flow = teamId === 'home' ? 'penalty_home' : 'penalty_away';
      playSoundPad(findPadForFlow(flow));
    },
    [findPadForFlow, playSoundPad],
  );

  const handleStartHomeGoalMusic = useCallback(() => {
    playSoundPad(findPadForFlow('goal_home'));
  }, [findPadForFlow, playSoundPad]);

  const handleStartAwayRestartMusic = useCallback(() => {
    const currentPads = useAppStore.getState().soundPads;
    const pad =
      findPadForFlow('goal_away') ??
      currentPads.find(
        (p) => p.category === 'faceoff_off' && p.tracks.length > 0,
      ) ??
      currentPads.find((p) => p.category === 'hype' && p.tracks.length > 0);
    playSoundPad(pad);
  }, [findPadForFlow, playSoundPad]);

  const handleFadeOut = useCallback(() => {
    ttsService.stop();
    void audioController.fadeOutAndPause(settings.fadeOutDurationMs);
  }, [settings.fadeOutDurationMs]);

  const handleHardStop = useCallback(() => {
    ttsService.stop();
    void audioController.hardStop();
  }, []);

  const handleToggleDuck = useCallback(() => {
    if (audioController.getState().isDucked) {
      void audioController.restoreVolume(1.0, 400);
    } else {
      void audioController.duckVolume(settings.duckVolume, 400);
    }
  }, [settings.duckVolume]);

  const handleConnectSpotify = useCallback(() => {
    if (!settings.spotifyClientId.trim()) {
      setMode('setup');
      setBannerMessage(
        'Ange ditt Spotify Client ID under "Spotify, Inställningar & Backup" innan du ansluter.',
      );
      return;
    }

    void startSpotifyLogin(
      settings.spotifyClientId,
      settings.spotifyRedirectUri,
    ).catch((err: unknown) => {
      setBannerMessage(
        err instanceof Error
          ? err.message
          : 'Kunde inte starta Spotify-inloggning.',
      );
    });
  }, [settings.spotifyClientId, settings.spotifyRedirectUri]);

  const handleLogoutSpotify = useCallback(() => {
    logoutSpotify();
    spotifyPlayerService.disconnect();
    setIsSpotifyAuthenticated(false);
    audioController.setSimulatedMode('Utloggad från Spotify – Simulerat Läge');
  }, []);

  const handlePreviewTrack = useCallback(
    (track: TrackCue, volume: number) => {
      void audioController.playAt(
        track.trackUri,
        track.startTimeMs,
        volume,
        5000,
        track,
        {
          fadeWhenPlaying: settings.crossfadeEnabled,
          fadeOutMs: settings.crossfadeDurationMs,
          fadeInMs: settings.crossfadeDurationMs,
        },
      );
    },
    [settings.crossfadeEnabled, settings.crossfadeDurationMs],
  );

  const handleTriggerPadById = useCallback(
    (padId: string) => {
      const pad = useAppStore.getState().soundPads.find((p) => p.id === padId);
      if (!pad) {
        return;
      }
      if (pad.triggerFlow === 'goal_home') {
        setActiveModal({ type: 'goal', teamId: 'home' });
        return;
      }
      if (pad.triggerFlow === 'goal_away') {
        setActiveModal({ type: 'goal', teamId: 'away' });
        return;
      }
      if (pad.triggerFlow === 'penalty_home') {
        setActiveModal({ type: 'penalty', teamId: 'home' });
        return;
      }
      if (pad.triggerFlow === 'penalty_away') {
        setActiveModal({ type: 'penalty', teamId: 'away' });
        return;
      }
      playSoundPad(pad);
    },
    [playSoundPad],
  );

  useKeyboardShortcuts({
    isModalOpen: activeModal !== null,
    keyBindings: settings.keyBindings,
    fadeOutDurationMs: settings.fadeOutDurationMs,
    duckVolume: settings.duckVolume,
    isDucked: audioState.isDucked,
    onFadeOut: handleFadeOut,
    onHardStop: handleHardStop,
    onToggleDuck: handleToggleDuck,
    onGoalHome: () => setActiveModal({ type: 'goal', teamId: 'home' }),
    onGoalAway: () => setActiveModal({ type: 'goal', teamId: 'away' }),
    onPenaltyHome: () => setActiveModal({ type: 'penalty', teamId: 'home' }),
    onPenaltyAway: () => setActiveModal({ type: 'penalty', teamId: 'away' }),
    onTriggerPadById: handleTriggerPadById,
    onModalDigit: (digit) => modalRef.current?.onDigit(digit),
    onModalBackspace: () => modalRef.current?.onBackspace(),
    onModalEnter: () => modalRef.current?.onEnter(),
    onModalEscape: () => modalRef.current?.onEscape(),
  });

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <TopBar
        mode={mode}
        onChangeMode={setMode}
        audioState={audioState}
        isSpotifyAuthenticated={isSpotifyAuthenticated}
        hasSpotifyClientId={Boolean(settings.spotifyClientId.trim())}
        duckVolume={settings.duckVolume}
        keyBindings={settings.keyBindings}
        matchProfiles={matchProfiles}
        activeProfileId={activeProfileId}
        onSelectProfile={(profileId) =>
          activateMatchProfile(profileId, { loadTeams: false })
        }
        onConnectSpotify={handleConnectSpotify}
        onReconnectSpotify={() => void connectSpotifySdk()}
        onLogoutSpotify={handleLogoutSpotify}
        onVolumeChange={(vol) => void audioController.setVolumeImmediate(vol)}
        onFadeOut={handleFadeOut}
        onHardStop={handleHardStop}
        onToggleDuck={handleToggleDuck}
      />

      {bannerMessage && (
        <div className="mx-auto mt-3 w-full max-w-[1600px] px-4">
          <div className="flex items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-950/50 px-4 py-2.5 text-sm text-amber-200">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 text-amber-400" />
              <span>{bannerMessage}</span>
            </div>
            <button
              type="button"
              onClick={() => setBannerMessage(null)}
              aria-label="Stäng meddelande"
              className="rounded p-1 hover:bg-amber-900/50 cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      <main className="flex-1">
        {mode === 'match' ? (
          <MatchView
            teams={teams}
            soundPads={soundPads}
            soundboardGroups={settings.soundboardGroups}
            audioState={audioState}
            keyBindings={settings.keyBindings}
            savedRosters={savedRosters}
            matchProfiles={matchProfiles}
            activeProfileId={activeProfileId}
            onSelectRoster={(rosterId, targetTeamId) =>
              loadRosterFromLibrary(rosterId, targetTeamId)
            }
            onSelectProfile={(profileId) =>
              activateMatchProfile(profileId, { loadTeams: false })
            }
            onTriggerGoal={(teamId) =>
              setActiveModal({ type: 'goal', teamId })
            }
            onTriggerPenalty={(teamId) =>
              setActiveModal({ type: 'penalty', teamId })
            }
            onTriggerSoundPad={playSoundPad}
          />
        ) : (
          <SetupView
            onPreviewTrack={handlePreviewTrack}
            onStopAudio={handleHardStop}
            onReconnectSpotify={() => void connectSpotifySdk()}
          />
        )}
      </main>

      {activeModal?.type === 'penalty' && (
        <PenaltyFlowModal
          ref={modalRef}
          team={teams[activeModal.teamId]}
          settings={settings}
          onUpsertPlayer={(playerNumber, playerName) =>
            upsertPlayer(activeModal.teamId, playerNumber, playerName)
          }
          onStartPenaltyMusic={handleStartPenaltyMusic}
          onDuckAudio={() =>
            void audioController.duckVolume(settings.duckVolume, 400)
          }
          onRestoreAudio={() => void audioController.restoreVolume(1.0, 400)}
          onFadeOutAndClose={() => {
            ttsService.stop();
            void audioController.fadeOutAndPause(settings.fadeOutDurationMs);
            setActiveModal(null);
          }}
          onKeepMusicAndClose={() => {
            ttsService.stop();
            void audioController.restoreVolume(1.0, 400);
            setActiveModal(null);
          }}
          onCancelClose={() => {
            ttsService.stop();
            setActiveModal(null);
          }}
        />
      )}

      {activeModal?.type === 'goal' && (
        <GoalFlowModal
          ref={modalRef}
          team={teams[activeModal.teamId]}
          settings={settings}
          isMusicPlaying={audioState.isPlaying}
          onUpsertPlayer={(playerNumber, playerName) =>
            upsertPlayer(activeModal.teamId, playerNumber, playerName)
          }
          onStartHomeGoalMusic={handleStartHomeGoalMusic}
          onStartAwayRestartMusic={handleStartAwayRestartMusic}
          onToggleAwayGoalSilence={() =>
            updateSettings({ awayGoalSilence: !settings.awayGoalSilence })
          }
          onDuckAudio={() =>
            void audioController.duckVolume(settings.duckVolume, 400)
          }
          onRestoreAudio={() => void audioController.restoreVolume(1.0, 400)}
          onFadeOutAndClose={() => {
            ttsService.stop();
            void audioController.fadeOutAndPause(settings.fadeOutDurationMs);
            setActiveModal(null);
          }}
          onKeepMusicAndClose={() => {
            ttsService.stop();
            void audioController.restoreVolume(1.0, 400);
            setActiveModal(null);
          }}
          onCancelClose={() => {
            ttsService.stop();
            setActiveModal(null);
          }}
        />
      )}
    </div>
  );
}

export default App;
