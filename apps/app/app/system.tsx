// Trạng thái & cấu hình (SystemView.js): live status (5 s), RPC services, work outside the gateway, public address +
// LINE webhook, checks & maintenance, publish accounts, Engine & model defaults, config/studio.yaml (read-only; secrets
// stay in .env and are never shown).
import { ScrollView, View } from 'react-native';

import { AccountsCard } from '@/components/library/AccountsCard';
import { ClaudeApiCard } from '@/components/system/ClaudeApiCard';
import { DevicesCard } from '@/components/system/DevicesCard';
import { WorkersPill } from '@/components/system/WorkersPill';
import { CapabilitiesCard, ConfigCard, EnginesCard, MaintenanceCard, OrphansCard, PublicUrlCard, ServicesCard, StatusCard } from '@/components/system/cards';
import { PageHeader } from '@/components/ui';
import { useConfig, useEngines } from '@/queries/library';
import { useCapability, useStatus } from '@/queries/system';

export default function System() {
  const status = useStatus();
  const engines = useEngines();
  const cfg = useConfig();
  const machine = useCapability('ops.machine');
  const s = status.data;
  const half = 'min-w-0 xl:flex-1';
  return (
    <ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6" keyboardShouldPersistTaps="handled">
      <PageHeader title="Trạng thái & cấu hình" subtitle="Tự làm mới mỗi 5 giây." />
      <WorkersPill />
      <View className="gap-5 xl:flex-row">
        <View className={half}><StatusCard s={s} error={status.error} /></View>
        <View className={half}><ServicesCard /></View>
      </View>
      <CapabilitiesCard />
      <OrphansCard items={s?.orphans ?? []} />
      <View className="gap-5 xl:flex-row xl:items-start">
        {machine === false ? null : <View className={half}><PublicUrlCard s={s} /></View>}
        <View className={half}><MaintenanceCard /></View>
      </View>
      <DevicesCard />
      <AccountsCard />
      <EnginesCard cat={engines.data} mode={s?.creative_mode} />
      <ClaudeApiCard />
      <ConfigCard cfg={cfg.data} />
    </ScrollView>
  );
}
