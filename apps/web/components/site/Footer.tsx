export default function Footer() {
  return (
    <footer className="relative overflow-hidden border-t border-line pt-10">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 font-sub text-sm text-muted">
        <span>Sandbox only. No real money moves.</span>
        <a className="hover:text-paper" href="/login">Dashboard</a>
      </div>
      <p aria-hidden className="pointer-events-none select-none text-center font-hero text-[22vw] leading-[0.8] tracking-tight text-paper/[0.05]">
        Countersign
      </p>
    </footer>
  );
}
