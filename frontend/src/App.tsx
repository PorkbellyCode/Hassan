import { useEffect, useState, type MouseEvent } from "react";
import Demo from "./pages/Demo";
import BuyKorea from "./pages/BuyKorea";

const PAGES = [
  { path: "/", label: "마진 판정", title: "해외 소싱 봇 데모" },
  { path: "/buykorea", label: "buyKOREA 인콰이어리", title: "buyKOREA 인콰이어리 수집" },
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

  const go = (e: MouseEvent<HTMLAnchorElement>, to: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    if (to !== location.pathname) history.pushState(null, "", to);
    setPath(to);
    scrollTo(0, 0);
  };

  return (
    <>
      <nav className="top" aria-label="화면">
        {PAGES.map((p) => (
          <a key={p.path} href={p.path} aria-current={p === page ? "page" : undefined} onClick={(e) => go(e, p.path)}>
            {p.label}
          </a>
        ))}
      </nav>
      {page.path === "/buykorea" ? <BuyKorea /> : <Demo />}
    </>
  );
}
