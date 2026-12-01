// Draws the block tree of lib/markdown (no HTML: Text / View only). Headings carry nativeID = their id (md-…), so the
// table of contents can jump to them (lib/anchor). Code blocks have a "Chép" button.
import { Fragment } from 'react';
import { Linking, Pressable, ScrollView, Text, View } from 'react-native';

import { copyText } from '@/lib/clipboard';
import type { Block, Span } from '@/lib/markdown';

const H_SIZE = ['', 'text-2xl', 'text-xl', 'text-base', 'text-sm'];

function SpanText({ s }: { s: Span }) {
  const style = `${s.b ? 'font-semibold text-slate-900 dark:text-slate-100' : ''} ${s.i ? 'italic' : ''}`;
  if (s.t === 'code') {
    return <Text className={`rounded bg-slate-100 px-1 font-mono text-[0.9em] dark:bg-slate-800 ${style}`}>{s.text}</Text>;
  }
  if (s.t === 'link') {
    return (
      <Text accessibilityRole="link" className={`text-indigo-500 underline ${style}`} onPress={() => void Linking.openURL(s.href!)}>
        {s.text}
      </Text>
    );
  }
  return <Text className={style}>{s.text}</Text>;
}

export function Spans({ spans }: { spans: Span[] }) {
  return <>{spans.map((s, i) => <SpanText key={i} s={s} />)}</>;
}

function CodeBlock({ text }: { text: string }) {
  return (
    <View className="relative my-2">
      <ScrollView horizontal className="rounded-lg bg-slate-950" contentContainerClassName="p-3 pr-16">
        <Text selectable className="font-mono text-xs text-slate-100">{text}</Text>
      </ScrollView>
      <Pressable accessibilityRole="button" onPress={() => void copyText(text, 'Đã chép.')}
        className="absolute right-2 top-2 rounded bg-white/10 px-2 py-0.5">
        <Text className="text-[11px] text-slate-100">Chép</Text>
      </Pressable>
    </View>
  );
}

function ListBlock({ b }: { b: Extract<Block, { t: 'list' }> }) {
  return (
    <View className="my-2 gap-1 pl-2">
      {b.items.map((item, i) => (
        <View key={i} className="flex-row gap-2">
          <Text className="w-5 text-right text-slate-500">{b.ordered ? `${b.start + i}.` : '•'}</Text>
          <View className="min-w-0 flex-1"><Blocks blocks={item} tight /></View>
        </View>
      ))}
    </View>
  );
}

function TableBlock({ b }: { b: Extract<Block, { t: 'table' }> }) {
  return (
    <ScrollView horizontal className="my-3">
      <View className="min-w-full">
        <View className="flex-row border-b border-slate-300 dark:border-slate-700">
          {b.head.map((c, i) => <Text key={i} className="w-56 px-2 py-1.5 text-xs font-semibold"><Spans spans={c} /></Text>)}
        </View>
        {b.rows.map((r, i) => (
          <View key={i} className="flex-row border-b border-slate-200 dark:border-slate-800">
            {r.map((c, j) => <Text key={j} className="w-56 px-2 py-1.5 text-xs"><Spans spans={c} /></Text>)}
          </View>
        ))}
      </View>
    </ScrollView>
  );
}

/** tight: a list item's first paragraph has no margin (as <li> in the source) */
export function Blocks({ blocks, tight = false }: { blocks: Block[]; tight?: boolean }) {
  return (
    <>
      {blocks.map((b, i) => {
        switch (b.t) {
          case 'h':
            return (
              <Text key={i} nativeID={b.id} accessibilityRole="header"
                className={`${H_SIZE[b.level]} mb-2 mt-6 font-semibold text-slate-900 dark:text-slate-100`}>
                <Spans spans={b.spans} />
              </Text>
            );
          case 'p':
            return <Text key={i} className={`${tight && i === 0 ? '' : 'my-2'} leading-relaxed text-slate-700 dark:text-slate-300`}><Spans spans={b.spans} /></Text>;
          case 'code': return <CodeBlock key={i} text={b.text} />;
          case 'hr': return <View key={i} className="my-6 h-px bg-slate-200 dark:bg-slate-800" />;
          case 'table': return <TableBlock key={i} b={b} />;
          case 'quote':
            return (
              <View key={i} className="my-2 rounded-r border-l-4 border-amber-500/60 bg-amber-500/5 py-1 pl-3 pr-2">
                <Blocks blocks={b.blocks} />
              </View>
            );
          case 'list': return <ListBlock key={i} b={b} />;
          default: return <Fragment key={i} />;
        }
      })}
    </>
  );
}
