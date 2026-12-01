// [Engine] → [Claude model] or [Nguồn → Model] (EngineFields of EnginePicker.js): fixed columns on wide screens, one
// under another on phones; under it whether the model fits the step and a note when job data goes to an API provider.
import { useState } from 'react';
import { Text, View } from 'react-native';

import type { EngineCatalog } from '@/api/types';
import {
  CLAUDE_LOGIN_HINT, claudeLoggedOut, claudeOptions, ENGINE_LABEL, engineOptions, fitHint, hiddenCount, modelOptions, sourceOf,
  sourceOptions,
} from '@/lib/engines';

import { Select } from './Fields';

/**
 * Model dự phòng (FallbackFields of EnginePicker.js): Local-AI models tried in order when the model fails (503 / quá
 * tải, rate limit, timeout, hết quota) — one [Nguồn → Model] row per slot. value[i] '' = none (slot 1: theo config).
 */
export function FallbackPicker({ cat, value, onChange, inherit = [], stage = '', testID = 'fallback' }: {
  cat: EngineCatalog;
  value: string[];
  onChange: (v: string[]) => void;
  inherit?: string[];
  stage?: string;
  testID?: string;
}) {
  const [picked, setPicked] = useState<string[]>([]);
  const srcOptions = sourceOptions(cat, stage);
  const firstSource = sourceOf(cat, '');
  const none = inherit.length ? `Theo config (${inherit.map((m) => m.split(':').pop()).join(', ')})` : '— Không dùng —';
  const set = (i: number, model: string) => {
    const next = [...value];
    while (next.length <= i) next.push('');
    next[i] = model;
    onChange(next);
  };
  return (
    <View testID={testID} className="gap-2">
      {[0, 1].map((i) => {
        const model = value[i] ?? '';
        const source = model ? sourceOf(cat, model) : picked[i] || firstSource;
        return (
          <View key={i} className="gap-1">
            <Text className="text-xs text-slate-500">{`Dự phòng ${i + 1}${i ? ' (khi dự phòng 1 cũng lỗi)' : ''}`}</Text>
            <View className="gap-2 md:flex-row">
              <View className="min-w-0 md:w-60">
                <Select value={source} options={srcOptions} testID={`${testID}-${i}-source`}
                  onChange={(s) => { const p = [...picked]; p[i] = s; setPicked(p); set(i, ''); }} />
              </View>
              <View className="min-w-0 md:flex-1">
                <Select value={model} testID={`${testID}-${i}-model`} onChange={(m) => set(i, m)}
                  options={modelOptions(cat, source, model, { blank: i ? '— Không dùng —' : none, stage })} />
              </View>
            </View>
          </View>
        );
      })}
    </View>
  );
}

/** one Local-AI model (the run-once model of a creative step: EngineFields localOnly of the old UI) — drawn like every
 * other model pick: [Local-AI] [Nguồn] [Model] + the fit hint and notes of EnginePicker; the engine is fixed (the step
 * runs on local-ai-agent / Ollama of this machine). */
export function ModelPicker({ cat, value, onChange, blank, stage = '', testID = 'model' }: {
  cat: EngineCatalog; value: string; onChange: (m: string) => void; blank: string; stage?: string; testID?: string;
}) {
  return (
    <EnginePicker cat={cat} value={{ engine: 'local', model: value, claude_model: '' }} onChange={(v) => onChange(v.model)}
      stage={stage} testID={testID} localOnly={{ blank }} />
  );
}

export interface EngineValue {
  engine: string;
  model: string;
  claude_model: string;
}

const FIT_TONE = { recommended: 'text-emerald-600 dark:text-emerald-400', ok: 'text-slate-500', avoid: 'text-red-600 dark:text-red-400' };

export function EnginePicker({ cat, value, onChange, inherit = null, stage = '', testID = 'engine', localOnly = null }: {
  cat: EngineCatalog;
  value: EngineValue;
  onChange: (v: EngineValue) => void;
  /** what an empty engine / model means (shown in the blank options) */
  inherit?: { engine?: string; model?: string } | null;
  stage?: string;
  testID?: string;
  /** engine fixed to Local-AI (ModelPicker); blank = what an empty model means */
  localOnly?: { blank: string } | null;
}) {
  const shown = value.engine || inherit?.engine || 'claude';
  // the source is a UI step only (not sent): follows the model, or what the person picked while no model is chosen
  const [pickedSource, setPickedSource] = useState('');
  const source = value.model ? sourceOf(cat, value.model) : pickedSource || sourceOf(cat, '');
  const src = cat.local.sources.find((s) => s.id === source);
  const inheritModel = inherit?.engine === 'local' && inherit.model ? ` (${inherit.model})` : '';
  const fit = shown === 'local' ? fitHint(cat, value.model, stage) : null;
  const hidden = hiddenCount(cat);
  return (
    <View testID={testID} className="gap-1">
      <View className="gap-2 md:flex-row">
        <View className="md:w-52">
          <Select value={value.engine} disabled={!!localOnly} testID={`${testID}-engine`}
            options={localOnly ? [{ value: 'local', label: ENGINE_LABEL.local ?? 'Local-AI' }] : engineOptions(cat, inherit, value.engine)}
            onChange={(engine) => onChange({ ...value, engine })} />
        </View>
        {shown === 'claude' ? (
          <View className="min-w-0 md:flex-1">
            <Select value={value.claude_model} options={claudeOptions(cat, !!inherit)} testID={`${testID}-claude`}
              onChange={(claude_model) => onChange({ ...value, claude_model })} />
          </View>
        ) : null}
        {shown === 'local' ? (
          <>
            <View className="min-w-0 md:w-60">
              <Select value={source} options={sourceOptions(cat, stage)} testID={`${testID}-source`}
                onChange={(s) => { setPickedSource(s); onChange({ ...value, model: '' }); }} />
            </View>
            <View className="min-w-0 md:flex-1">
              <Select value={value.model} testID={`${testID}-model`} onChange={(model) => onChange({ ...value, model })}
                options={modelOptions(cat, source, value.model, { blank: localOnly?.blank ?? (inherit ? `Theo mặc định${inheritModel}` : 'Tự chọn theo máy'), stage })} />
            </View>
          </>
        ) : null}
        {shown === 'chat' ? (
          <View className="min-w-0 justify-center md:flex-1">
            <Text className="text-xs text-slate-500">{ENGINE_LABEL.chat}: runner dừng ở mỗi bước sáng tạo, chờ agent trong cửa sổ chat — không chọn model.</Text>
          </View>
        ) : null}
      </View>
      {fit ? <Text className={`text-[11px] ${FIT_TONE[fit.fit]}`}>{fit.text}</Text> : null}
      {shown === 'claude' && claudeLoggedOut(cat)
        ? <Text testID={`${testID}-login`} className="text-[11px] text-red-600 dark:text-red-400">{CLAUDE_LOGIN_HINT}</Text> : null}
      {shown === 'local' && src?.external && value.model
        ? <Text className="text-[11px] text-amber-600 dark:text-amber-400">Dữ liệu job (chủ đề, research, kịch bản) sẽ gửi tới nhà cung cấp này.</Text> : null}
      {shown === 'local' && hidden
        ? <Text className="text-[10px] text-slate-400">Đã ẩn {hidden} model không viết được chữ (TTS, embedding, ảnh, nhạc, live…); model hết quota / hết credit hiện mờ.</Text> : null}
    </View>
  );
}
