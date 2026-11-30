import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from 'react'

interface Props extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  error?: string
  hint?: ReactNode
}

/** Labelled input with hint and error wired up for screen readers. */
export const FormField = forwardRef<HTMLInputElement, Props>(function FormField({ label, error, hint, id, className, ...rest }, ref) {
  const auto = useId()
  const inputId = id ?? auto
  const describedBy = [hint && `${inputId}-hint`, error && `${inputId}-error`].filter(Boolean).join(' ') || undefined
  return (
    <div>
      <label htmlFor={inputId} className="mb-1 block text-sm font-semibold text-neutral-800">{label}</label>
      <input
        ref={ref}
        id={inputId}
        aria-invalid={!!error}
        aria-describedby={describedBy}
        className={`h-12 w-full rounded-lg border bg-white px-3 text-base ${error ? 'border-danger' : 'border-neutral-300 focus:border-brand-500'} ${className ?? ''}`}
        {...rest}
      />
      {hint && <p id={`${inputId}-hint`} className="mt-1 text-sm text-neutral-600">{hint}</p>}
      {error && <p id={`${inputId}-error`} className="mt-1 text-sm font-medium text-danger">{error}</p>}
    </div>
  )
})
