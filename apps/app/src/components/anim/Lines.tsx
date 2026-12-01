// The lines of a cartoon episode, each editable (Episode.js LineRow): who says it, the words (+ the subtitles when they
// differ), face, arms, move. A new speaker brings his faces / arms: a face or arm he does not have becomes his first one.
import { Play } from 'lucide-react-native';
import { ScrollView, Text, View } from 'react-native';

import type { AnimCast, AnimLine } from '@/api/types';
import { Button, Input, Select } from '@/components/ui';
import { ACT, EXPR, lineDraft, ownSubtitle, POSE, speakerOf, type LineDraft } from '@/lib/anim';

const W = { id: 'w-28', who: 'w-32', words: 'w-72', face: 'w-32', arms: 'w-32', act: 'w-32' };

/** a new speaker: keep the face / arms he has, else his first */
export function withSpeaker(d: LineDraft, cast: AnimCast[], who: string): LineDraft {
  const c = speakerOf(cast, who);
  return {
    ...d, who,
    emotion: c.expressions.includes(d.emotion) ? d.emotion : (c.expressions[0] ?? ''),
    pose: c.poses.includes(d.pose) ? d.pose : (c.poses[0] ?? ''),
  };
}

function LineRow({ ln, d, cast, disabled, onChange, onSeek }: {
  ln: AnimLine; d: LineDraft; cast: AnimCast[]; disabled: boolean; onChange: (d: LineDraft) => void; onSeek?: () => void;
}) {
  const who = speakerOf(cast, d.who);
  return (
    <View className="flex-row items-start gap-2 border-b border-slate-100 py-2 dark:border-slate-800" testID={`line-${ln.id}`}>
      <View className={`${W.id} gap-1`}>
        {onSeek ? <View className="self-start"><Button small icon={Play} label={ln.id} hint="Xem từ câu này" onPress={onSeek} /></View>
          : <Text className="text-xs font-semibold text-slate-600 dark:text-slate-300">{ln.id}</Text>}
        <Text className="text-xs text-slate-500">
          cảnh {(ln.scene ?? 0) + 1}{ln.voice_s ? ` · ${ln.voice_s.toFixed(1)}s` : ''}
          {ln.voice_ok ? '' : <Text className="font-bold text-amber-600"> · chưa có giọng</Text>}
        </Text>
      </View>
      <View className={W.who}><Select value={d.who} disabled={disabled} onChange={(v) => onChange(withSpeaker(d, cast, v))}
        options={cast.map((c) => ({ value: c.puppet, label: c.name }))} testID={`who-${ln.id}`} /></View>
      <View className={`${W.words} gap-1`}>
        <Input value={d.narration} editable={!disabled} onChangeText={(narration) => onChange({ ...d, narration })} multiline numberOfLines={2} maxLength={600}
          className="text-sm" testID={`words-${ln.id}`} />
        {ownSubtitle(ln) ? (
          <Input value={d.subtitle_text} editable={!disabled} onChangeText={(subtitle_text) => onChange({ ...d, subtitle_text })} maxLength={600}
            accessibilityHint="Phụ đề (số viết bằng chữ số)" className="py-1 text-xs" />
        ) : null}
      </View>
      <View className={W.face}><Select value={d.emotion} disabled={disabled} onChange={(emotion) => onChange({ ...d, emotion })}
        options={who.expressions.map((e) => ({ value: e, label: EXPR[e] || e }))} /></View>
      <View className={W.arms}><Select value={d.pose} disabled={disabled} onChange={(pose) => onChange({ ...d, pose })}
        options={who.poses.map((p) => ({ value: p, label: POSE[p] || p }))} /></View>
      <View className={W.act}><Select value={d.action} disabled={disabled} onChange={(action) => onChange({ ...d, action })}
        options={[{ value: '', label: '—' }, ...Object.keys(ACT).map((a) => ({ value: a, label: ACT[a]! }))]} /></View>
    </View>
  );
}

export function LinesTable({ lines, cast, drafts, disabled, onChange, onSeek }: {
  lines: AnimLine[]; cast: AnimCast[]; drafts: Record<string, LineDraft>; disabled: boolean;
  onChange: (d: LineDraft) => void; onSeek?: (ln: AnimLine) => void;
}) {
  const head = 'text-[11px] uppercase text-slate-500';
  return (
    <ScrollView horizontal>
      <View>
        <View className="flex-row gap-2 pb-1">
          <Text className={`${W.id} ${head}`}>Câu</Text><Text className={`${W.who} ${head}`}>Ai nói</Text><Text className={`${W.words} ${head}`}>Lời</Text>
          <Text className={`${W.face} ${head}`}>Mặt</Text><Text className={`${W.arms} ${head}`}>Tay</Text><Text className={`${W.act} ${head}`}>Hành động</Text>
        </View>
        {lines.map((ln) => (
          <LineRow key={ln.id} ln={ln} d={drafts[ln.id] ?? lineDraft(ln)} cast={cast} disabled={disabled} onChange={onChange}
            onSeek={onSeek ? () => onSeek(ln) : undefined} />
        ))}
      </View>
    </ScrollView>
  );
}
