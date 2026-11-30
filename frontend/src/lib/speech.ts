/**
 * Spoken guidance with the phone's built-in voice (Web Speech API).
 * Nothing is sent to a server. Prefers a Kenyan English voice where the device has one.
 */

export function speechSupported() {
  return typeof window !== 'undefined' && 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window
}

function pickVoice(): SpeechSynthesisVoice | undefined {
  const voices = window.speechSynthesis.getVoices()
  return (
    voices.find((v) => v.lang === 'en-KE') ??
    voices.find((v) => v.lang === 'en-GB') ??
    voices.find((v) => v.lang?.startsWith('en'))
  )
}

export function speak(text: string, { interrupt = true } = {}) {
  if (!speechSupported()) return false
  try {
    if (interrupt) window.speechSynthesis.cancel()
    const u = new SpeechSynthesisUtterance(text)
    const voice = pickVoice()
    if (voice) u.voice = voice
    u.lang = voice?.lang ?? 'en-GB'
    u.rate = 0.95
    window.speechSynthesis.speak(u)
    return true
  } catch {
    return false
  }
}

export function stopSpeaking() {
  if (speechSupported()) window.speechSynthesis.cancel()
}
