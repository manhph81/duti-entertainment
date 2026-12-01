// Duti Paint (GameView.js): apps/game/duti_pain.html at /ui/duti_pain.html — bé học chữ cái, chữ số & tô màu — embedded sandboxed (components/game).
// Voice: the game plays the studio's AI voice (VieNeu) once ./scripts/game_voice.sh (task game_voice) made it.
import { AudioLines, ExternalLink, RotateCcw } from 'lucide-react-native';
import { Linking, Platform, Text, View } from 'react-native';

import { GAME_PAGE } from '@/api/game';
import { useRunTask } from '@/components/jobs/TaskLogHost';
import { GameFrame } from '@/components/game/GameFrame';
import { Button, CapOff, Command } from '@/components/ui';
import { useGameVoice } from '@/queries/game';
import { useTaskOff } from '@/queries/system';

function VoiceBar() {
  const q = useGameVoice();
  const task = useRunTask();
  const off = useTaskOff('game_voice');
  const info = q.data ?? null;
  return (
    <View className="flex-row flex-wrap items-center gap-2" testID="game-voice">
      <Text className={`text-xs ${info ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'}`}>
        {q.isPending ? '🎙 …' : info ? `🎙 Giọng AI: ${info.voice} · ${info.count} câu`
          : '🎙 Chưa có giọng AI — game đang dùng giọng của trình duyệt (hay đọc sai tiếng Việt)'}
      </Text>
      {off ? <CapOff reason={off} what="Tạo giọng AI" /> : <>
      <Button small kind={info ? 'ghost' : 'primary'} icon={AudioLines} label={info ? 'Tạo câu còn thiếu' : 'Tạo giọng đọc AI'} busy={task.pending}
        hint="Đọc mọi câu của game bằng VieNeu (giọng tts.voice) — lần đầu vài phút, dùng GPU. Xong: tải lại trang." testID="game-voice-make"
        onPress={() => void task.run('game_voice', {})} />
      {info ? (
        <Button small icon={RotateCcw} label="Đọc lại tất cả" busy={task.pending} testID="game-voice-force"
          onPress={() => void task.run('game_voice', { force: '1' }, { title: 'Đọc lại tất cả?', text: 'Đọc lại mọi câu của game bằng VieNeu (vài phút, dùng GPU).' })} />
      ) : null}
      </>}
      <Command cmd="./scripts/game_voice.sh   · câu đọc sai: ghi cách đọc vào apps/game/games/duti_pain/voice/say.json rồi chạy lại" />
    </View>
  );
}

export default function Game() {
  return (
    <View className="flex-1 gap-2 p-3 lg:p-4">
      <View className="flex-row flex-wrap items-start justify-between gap-2">
        <View className="min-w-0 flex-1 gap-1">
          <Text accessibilityRole="header" className="text-lg font-semibold text-slate-900 dark:text-slate-100">Duti Paint</Text>
          <Text className="text-xs text-slate-500">Bé học chữ cái, chữ số & tô màu. Game chạy tách riêng (sandbox), không đụng tới dữ liệu studio.</Text>
          <VoiceBar />
        </View>
        {Platform.OS === 'web'
          ? <Button icon={ExternalLink} label="Mở tab riêng" onPress={() => void Linking.openURL(GAME_PAGE)} testID="game-open" /> : null}
      </View>
      <GameFrame />
    </View>
  );
}
