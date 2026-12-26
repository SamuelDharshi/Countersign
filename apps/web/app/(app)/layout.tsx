import Nav from "@/components/Nav";
import SceneLayer from "@/components/site/SceneLayer";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative flex min-h-screen flex-col bg-ink font-sub text-paper">
      <SceneLayer dim />
      <div className="relative z-10 flex min-h-screen flex-col">
        <Nav />
        {children}
      </div>
    </div>
  );
}
