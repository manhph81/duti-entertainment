// Web: a slider (the browser's range input).
export function Range({ value, min, max, step, onChange, label, testID }: {
  value: number; min: number; max: number; step: number; onChange: (v: number) => void; label: string; testID?: string;
}) {
  return (
    <input type="range" aria-label={label} title={label} data-testid={testID} min={min} max={max} step={step} value={value}
      onChange={(e) => onChange(Number(e.currentTarget.value))} style={{ flex: 1, minWidth: 80, accentColor: '#4f46e5' }} />
  );
}
