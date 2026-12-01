// Claude API (ADR-0013, PLAN G8.6): the studio owner turns the paid engine on with a daily + monthly budget (USD).
// Shows what was spent and whether the key is there — never the key. Where the machine has Claude CLI, engine claude
// stays `claude -p`: the API is only for machines / hosting without it.
import { CircleDollarSign, Save } from 'lucide-react-native';
import { useState } from 'react';
import { Text, View } from 'react-native';

import type { ClaudeApiStatus } from '@/api/types';
import { SkeletonText } from '@/components/skeleton';
import { Button, Card, Checkbox, Input, Label } from '@/components/ui';
import { claudeApiBody, claudeApiError, claudeApiForm, usd, type ClaudeApiForm } from '@/lib/system';
import { useClaudeApi, useSetClaudeApi } from '@/queries/system';
import { toast } from '@/stores/feedback';

function Editor({ s }: { s: ClaudeApiStatus }) {
  const save = useSetClaudeApi();
  const [f, setF] = useState<ClaudeApiForm>(() => claudeApiForm(s));
  const err = claudeApiError(f);
  const submit = () => {
    if (err) {
      toast(err, { type: 'error' });
      return;
    }
    save.mutate(claudeApiBody(f), {
      onSuccess: (r) => toast(r.enabled ? 'Đã bật Claude API với trần ngân sách mới.' : 'Đã tắt Claude API.', { type: 'success' }),
      onError: (e) => toast(e.message, { type: 'error', ms: 8000 }),
    });
  };
  const line = 'text-xs text-slate-500';
  return (
    <View className="gap-3">
      <Checkbox checked={f.enabled} onChange={(v) => setF({ ...f, enabled: v })} testID="claude-api-enabled">
        Bật engine claude qua Claude API (tính tiền theo token)
      </Checkbox>
      <View className="flex-row flex-wrap gap-3">
        <View className="w-40">
          <Label text="Trần mỗi ngày (USD)">
            <Input value={f.daily} onChangeText={(v) => setF({ ...f, daily: v })} keyboardType="decimal-pad" testID="claude-api-daily" />
          </Label>
        </View>
        <View className="w-40">
          <Label text="Trần mỗi tháng (USD)">
            <Input value={f.monthly} onChangeText={(v) => setF({ ...f, monthly: v })} keyboardType="decimal-pad" testID="claude-api-monthly" />
          </Label>
        </View>
      </View>
      {err ? <Text className="text-xs text-red-500" testID="claude-api-error">{err}</Text> : null}
      <View className="flex-row flex-wrap items-center gap-3">
        <Button kind="primary" icon={Save} label="Lưu" busy={save.isPending} onPress={submit} testID="claude-api-save" />
      </View>
      <View className="gap-0.5" testID="claude-api-spent">
        <Text className="text-sm text-slate-700 dark:text-slate-300">
          Hôm nay {usd(s.spent_today_usd)} / {usd(s.daily_budget_usd)} · tháng này {usd(s.spent_month_usd)} / {usd(s.monthly_budget_usd)}
        </Text>
        <Text className={line}>
          Model: {Object.entries(s.models).map(([a, id]) => `${a} = ${id}`).join(' · ')} (mặc định {s.default_model}; sửa ở config/studio.yaml)
        </Text>
        {!s.key_set ? <Text className="text-xs text-amber-600 dark:text-amber-300" testID="claude-api-nokey">Chưa có ANTHROPIC_API_KEY (.env của máy / secret store của hosting) — bật cũng chưa gọi được.</Text> : null}
        {!s.sdk ? <Text className="text-xs text-amber-600 dark:text-amber-300">Thiếu thư viện anthropic trong môi trường Python (uv sync).</Text> : null}
        {s.cli_first ? <Text className={line} testID="claude-api-cli">Máy này có Claude CLI: engine claude chạy bằng claude -p (gói Claude), không dùng API trả tiền.</Text> : null}
        <Text className={line}>Sắp vượt trần → job dừng ở bước đó, chờ bạn tăng trần / đổi engine rồi Chạy tiếp.</Text>
      </View>
    </View>
  );
}

export function ClaudeApiCard() {
  const q = useClaudeApi();
  return (
    <Card title="Claude API (trả tiền, có trần ngân sách)" icon={CircleDollarSign} testID="claude-api-card">
      {q.data ? <Editor key={`${q.data.set_at ?? ''}`} s={q.data} /> : q.error ? <Text className="text-sm text-red-500">{q.error.message}</Text> : <SkeletonText lines={4} />}
    </Card>
  );
}
