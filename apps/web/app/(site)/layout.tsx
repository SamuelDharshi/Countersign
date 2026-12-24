import Footer from "@/components/site/Footer";
import SiteNav from "@/components/site/SiteNav";

export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-ink text-paper">
      <SiteNav />
      <main>{children}</main>
      <Footer />
    </div>
  );
}
