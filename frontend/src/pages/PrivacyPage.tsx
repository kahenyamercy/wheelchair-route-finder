export function PrivacyPage() {
  return (
    <article className="mx-auto w-full max-w-2xl px-4 py-10 leading-relaxed">
      <p className="eyebrow">Privacy</p>
      <h1 className="mt-2 text-4xl">How this app uses your data</h1>
      <p className="mt-4 text-neutral-700">This app is a university research project. It collects as little personal data as it can.</p>

      <h2 className="mt-8 text-2xl">Your location</h2>
      <ul className="mt-2 list-disc space-y-1 pl-6 text-neutral-800">
        <li>Used only when you tap “Use my location”, “My location” or “Start navigation”, and only if you allow it.</li>
        <li>During navigation your position stays on your phone. It is not sent to our server.</li>
        <li>When you plan a route, the start and destination are sent to our server and to openrouteservice.org to calculate it. We keep only rounded points (about 110 m) for up to 30 days, then delete them.</li>
      </ul>

      <h2 className="mt-8 text-2xl">Barrier reports and photos</h2>
      <ul className="mt-2 list-disc space-y-1 pl-6 text-neutral-800">
        <li>Reports need an account so moderators can follow up and you can track them.</li>
        <li>Moderators see your display name, never your email.</li>
        <li>Once approved, a report’s description, location and photos are public on the map. Your name and email never are.</li>
        <li>Hidden location data (EXIF/GPS) is removed from photos when they are uploaded. Please avoid people’s faces and number plates.</li>
        <li>Rejected reports are kept for audit but are never shown publicly.</li>
      </ul>

      <h2 className="mt-8 text-2xl">Your account</h2>
      <ul className="mt-2 list-disc space-y-1 pl-6 text-neutral-800">
        <li>We store your email, optional display name and a securely hashed password.</li>
        <li>Moderation and administration actions are recorded in an audit log; IP addresses are stored only as a one-way hash.</li>
      </ul>

      <h2 className="mt-8 text-2xl">Map and routing data</h2>
      <p className="mt-2 text-neutral-800">Map data © OpenStreetMap contributors (ODbL). Routing by openrouteservice.org (HeiGIT).</p>

      <p className="mt-8 text-sm text-neutral-600">
        Data protection: this project follows Kenya’s Data Protection Act, 2019. To ask about or delete your data, contact the project owner.
      </p>
    </article>
  )
}
