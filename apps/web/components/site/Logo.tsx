import Link from "next/link";

export default function Logo({ className = "" }: { className?: string }) {
  return (
    <Link href="/" aria-label="Countersign home" className={`flex items-center gap-2.5 ${className}`}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/logo-mark.png" alt="" width={32} height={32} className="rounded-lg" />
      <span className="font-hero text-2xl leading-none text-paper">Countersign</span>
    </Link>
  );
}
