// Duti Paint: the AI voice manifest (a static file of the game; refetched after the game_voice task — TaskLogHost
// invalidates everything when a task ends).
import { useQuery } from '@tanstack/react-query';

import { gameVoiceManifest } from '@/api/game';
import { voiceInfo } from '@/lib/game';

import { keys } from './keys';

export const useGameVoice = () => useQuery({ queryKey: keys.game.voice, queryFn: gameVoiceManifest, select: voiceInfo });
