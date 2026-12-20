import { FEE_PERCENT } from "@/lib/money";

export default function Transparency() {
  return (
    <div className="space-y-4">
      <h1 className="text-3xl font-extrabold">How your traffic becomes money</h1>
      <section className="card"><h2 className="font-bold">What actually happens</h2><p className="mt-1">Partners (price-comparison, ad-verification and web-data companies) pay for access to real home connections. Your device relays some of their requests. We never see your browsing and the relay never reads your own traffic.</p></section>
      <section className="card overflow-x-auto"><h2 className="font-bold">Illustrative split</h2>
        <table className="mt-2 w-full text-sm"><tbody>
          <tr><td className="py-1">Partner pays Idlepay</td><td>$0.16 / GB</td></tr>
          <tr><td className="py-1">Paid to you</td><td>$0.10 / GB (about 60%)</td></tr>
          <tr><td className="py-1">Referral commissions, payment fees, fraud checks, running costs</td><td>$0.06 / GB</td></tr>
          <tr><td className="py-1">Withdrawal fee, taken when you cash out</td><td>{FEE_PERCENT}% of the amount withdrawn</td></tr>
          <tr><td className="py-1">What you keep after the fee</td><td>about $0.08 / GB</td></tr></tbody></table>
        <p className="muted mt-2">Rates vary by country and demand. These are placeholders until real partner contracts are signed.</p></section>
      <section className="card"><h2 className="font-bold">Be realistic</h2><p className="mt-1">The most you can earn is $10 a day, which means sharing 100 GB. Most people share far less. At 5 GB a day you would earn about $15 a month before the {FEE_PERCENT}% withdrawal fee.</p></section>
      <section className="card"><h2 className="font-bold">Your controls and rights</h2><p className="mt-1">Pause any time · Wi-Fi-only default · daily caps · see exactly what was shared · export or delete your data (GDPR / CCPA) · we never sell your personal data.</p></section>
      <section className="card"><h2 className="font-bold">Risks we tell you about</h2><p className="mt-1">Partners may only use shared connections for legitimate web access, and abusive use is banned in partner contracts and monitored. Check that your ISP or mobile plan permits sharing.</p></section>
    </div>
  );
}
