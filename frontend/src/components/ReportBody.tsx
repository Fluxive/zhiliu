import { useEffect, useMemo, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { visit, SKIP } from "unist-util-visit";
import type { Root, ElementContent } from "hast";
import type { SourceItem } from "../types";
import { formatReport } from "../reportFormat";
import "./report.css";

function annotate(sources: SourceItem[]) {
  const titles = new Map(sources.map(s => [s.ordinal + 1, s.title]));
  return () => (tree: Root) => {
    let section = 0;
    visit(tree, (node, index, parent) => {
      if (node.type === "element") {
        if (["code", "pre", "a"].includes(node.tagName)) return SKIP;
        const first = node.children[0];
        if (node.tagName === "p" && index === 0 && tree.children.length > 1 &&
            first?.type === "text" && /^统计范围[：:]/.test(first.value)) {
          node.properties.className = ["scope-note"];
        }
        if (/^h[1-6]$/.test(node.tagName)) {
          node.properties.id = "chapter-" + ++section;
          node.tagName = /h[12]/.test(node.tagName) ? "h3" : "h4";
          // Keep a long editorial note readable in the body while keeping the
          // table of contents focused on the actual section name.
          if (node.children.length === 1 && node.children[0].type === "text") {
            const match = /^(.*?)[（(](本期[^）)]{2,80})[）)]$/.exec(node.children[0].value.trim());
            if (match) {
              node.children = [
                {type: "text", value: match[1].trim()},
                {type: "element", tagName: "span", properties: {className: ["heading-note"]}, children: [{type: "text", value: `（${match[2]}）`}]},
              ];
            }
          }
        }
      }
      if (node.type !== "text" || index == null || !parent || parent.type !== "element") return;
      const parts = node.value.split(/(\[\d+\]|[+−-]?\d{1,12}(?:\.\d{1,9})?(?:[–~-]\d{1,12}(?:\.\d{1,9})?)?[ ]?(?:%|pp\b|ms\b|tok\/s\b|倍))/);
      if (parts.length === 1) return;
      const children: ElementContent[] = parts.map((value, n) => {
        if (n % 2 && !value.startsWith("[")) {
          return {type:"element", tagName:"span", properties:{className:["measure"]},
            children:[{type:"text",value}]};
        }
        const number = Number(value.slice(1,-1));
        if (n % 2 && titles.has(number)) {
          return {type:"element", tagName:"a", properties:{
            href:"#source-"+number, ariaLabel:"查看来源"+number,
            className:["inline-citation"], title:titles.get(number),
          }, children:[{type:"text",value}]};
        }
        return {type:"text",value};
      });
      parent.children.splice(index,1,...children);
      return index + children.length;
    });
  };
}

export function ReportBody({content, sources}: {content:string; sources:SourceItem[]}) {
  const body = useRef<HTMLDivElement>(null);
  const [sections, setSections] = useState<HTMLElement[]>([]);
  const [active, setActive] = useState("");
  const [expanded, toggle] = useState(false);
  useEffect(() => {
    const headings = Array.from(body.current!.querySelectorAll<HTMLElement>("h3,h4"));
    setSections(headings);
    const update = () => {
      const current = headings.filter(h => h.getBoundingClientRect().top <= 145).pop();
      setActive(current?.id ?? "");
    };
    update();
    window.addEventListener("scroll", update, {passive:true});
    return () => window.removeEventListener("scroll", update);
  }, [content]);
  const article = useMemo(() => (
    <Markdown remarkPlugins={[remarkGfm]} rehypePlugins={[annotate(sources)]}
      components={{
        p: ({className,children}) => className === "scope-note"
          ? <details className="scope-note"><summary>统计范围与核验说明</summary><p>{children}</p></details>
          : <p>{children}</p>,
        img: ({alt}) => alt || null,
        a: ({node, href, children, ...props}) => {
          if (href?.startsWith("#source-") && props.className === "inline-citation")
            return <a {...props} href={href}>{children}</a>;
          return href && /^https?:\/\//i.test(href)
            ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
            : <>{children}</>;
        },
        table: ({children}) => <div className="report-table" tabIndex={0}><table>{children}</table></div>,
      }}>{formatReport(content)}</Markdown>
  ), [content,sources]);

  return <div className="report-layout">
    {sections.length > 1 && <nav className="contents" aria-label="报告目录">
      <button aria-expanded={expanded} onClick={()=>toggle(!expanded)}>本期目录 · {sections.length} 节 <span>{expanded?"收起":"展开"}</span></button>
      <strong>本期目录</strong>
        <div>{sections.map((h,index)=><a key={h.id} href={"#"+h.id}
        aria-current={active===h.id?"location":undefined}
        onClick={()=>toggle(false)}><span>{String(index+1).padStart(2,"0")}</span>{h.querySelector(".heading-note") ? h.firstChild?.textContent : h.textContent}</a>)}
        {sources.length>0 && <a href="#sources-heading" onClick={()=>toggle(false)}>参考来源 · {sources.length}</a>}
      </div>
    </nav>}
    <div ref={body} className="report-text">{article}</div>
  </div>;
}
