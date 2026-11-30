import type { PreferenceOptions, Preferences } from '../lib/routing'

interface Props {
  options: PreferenceOptions
  value: Preferences
  onChange: (p: Preferences) => void
}

const selectCls = 'h-12 w-full rounded-lg border border-neutral-300 bg-white px-3 text-base'

/** Mobility settings. Presets fill the fields; any change makes it "custom". */
export function PreferencesForm({ options, value, onChange }: Props) {
  const set = (patch: Partial<Preferences>) => onChange({ ...value, ...patch, preset: 'custom' })
  return (
    <div className="grid gap-4">
      <div>
        <label htmlFor="pref-preset" className="mb-1 block text-sm font-semibold text-neutral-800">Starting point</label>
        <select id="pref-preset" className={selectCls} value={value.preset}
          onChange={(e) => {
            const preset = options.presets.find((p) => p.value === e.target.value)
            if (preset) onChange({ ...value, ...preset.values, preset: preset.value } as Preferences)
          }}>
          {options.presets.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
          <option value="custom">Custom</option>
        </select>
        <p className="mt-1 text-xs text-neutral-600">{options.note}</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="pref-type" className="mb-1 block text-sm font-semibold text-neutral-800">Wheelchair</label>
          <select id="pref-type" className={selectCls} value={value.wheelchair_type}
            onChange={(e) => set({ wheelchair_type: e.target.value as Preferences['wheelchair_type'] })}>
            {options.wheelchair_type.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="pref-incline" className="mb-1 block text-sm font-semibold text-neutral-800">Steepest slope</label>
          <select id="pref-incline" className={selectCls} value={value.maximum_incline}
            onChange={(e) => set({ maximum_incline: e.target.value })}>
            {options.maximum_incline.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="pref-kerb" className="mb-1 block text-sm font-semibold text-neutral-800">Highest sloped kerb</label>
          <select id="pref-kerb" className={selectCls} value={value.maximum_sloped_kerb}
            onChange={(e) => set({ maximum_sloped_kerb: e.target.value })}>
            {options.maximum_sloped_kerb.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="pref-width" className="mb-1 block text-sm font-semibold text-neutral-800">Narrowest path</label>
          <select id="pref-width" className={selectCls} value={value.minimum_width_m ?? ''}
            onChange={(e) => set({ minimum_width_m: e.target.value || null })}>
            <option value="">No limit (service default)</option>
            {['0.80', '0.90', '1.00', '1.20', '1.50'].map((w) => <option key={w} value={w}>{Number(w)} m or wider</option>)}
          </select>
        </div>
        <div className="sm:col-span-2">
          <label htmlFor="pref-smooth" className="mb-1 block text-sm font-semibold text-neutral-800">Surface smoothness</label>
          <select id="pref-smooth" className={selectCls} value={value.smoothness_type ?? ''}
            onChange={(e) => set({ smoothness_type: e.target.value || null })}>
            <option value="">No preference (service default)</option>
            {options.smoothness_type.map((c) => <option key={c.value} value={c.value}>At least: {c.label}</option>)}
          </select>
          <p className="mt-1 text-xs text-neutral-600">Width and smoothness only apply where they are mapped in OpenStreetMap.</p>
        </div>
      </div>
      <p className="text-sm text-neutral-700">Steps are always avoided.</p>
    </div>
  )
}
