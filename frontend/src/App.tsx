import { useEffect, useState, type MouseEvent } from "react";
import Collect from "./pages/Collect";
import Judgments from "./pages/Judgments";
import Proposals from "./pages/Proposals";
import BuyKorea from "./pages/BuyKorea";

const PAGES = [
  { path: "/", label: "수집", title: "수집 · 해외 소싱 봇" },
  { path: "/judgments", label: "판정", title: "판정 · 해외 소싱 봇" },
  { path: "/proposals", label: "제안서", title: "제안서 · 해외 소싱 봇" },
  { path: "/buykorea", label: "buyKOREA", title: "buyKOREA 인콰이어리 수집" },
];

export default function App() {
  const [path, setPath] = useState(location.pathname);
  useEffect(() => {
    const on = () => setPath(location.pathname);
    addEventListener("popstate", on);
    return () => removeEventListener("popstate", on);
  }, []);
  const page = PAGES.find((p) => p.path === path) ?? PAGES[0];
  useEffect(() => {
    document.title = page.title;
  }, [page]);

  const nav = (to: string) => {
    if (to !== location.pathname) history.pushState(null, "", to);
    setPath(to);
    scrollTo(0, 0);
  };
  const go = (e: MouseEvent<HTMLAnchorElement>, to: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    nav(to);
  };

  return (
    <>
      <nav className="top" aria-label="화면">
        {PAGES.slice(0, 3).map((p) => (
          <a key={p.path} href={p.path} aria-current={p === page ? "page" : undefined} onClick={(e) => go(e, p.path)}>
            {p.label}
          </a>
        ))}
      </nav>
      {page.path === "/buykorea" ? <BuyKorea /> : page.path === "/judgments" ? <Judgments go={nav} /> : page.path === "/proposals" ? <Proposals go={nav} /> : <Collect go={nav} />}
    </>
  );
}
