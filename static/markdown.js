"use strict";

// The small part of Markdown the orchestrator writes, built as elements: no text from an agent ever becomes HTML.
// Pictures come only from the workspace, through /pictures/: a remote one would tell its site that you read this.
const INLINE = /(`[^`]+`)|(!?\[[^\]]*\]\([^)\s]+\))|(\*\*[^*]+\*\*|__[^_]+__)|(\*[^*\s][^*]*\*|_[^_\s][^_]*_)/;
const WEB = /^https?:\/\//i;
const UPLOAD = /^(\.\/)?uploads\//;

function inline(text) {
  const parts = [];
  while (text) {
    const found = INLINE.exec(text);
    if (!found) { parts.push(text); break; }
    if (found.index) parts.push(text.slice(0, found.index));
    const [whole, code, link, strong] = found;
    if (code) parts.push(el("code", {}, whole.slice(1, -1)));
    else if (link) parts.push(linkOrPicture(whole));
    else if (strong) parts.push(el("strong", {}, ...inline(whole.slice(2, -2))));
    else parts.push(el("em", {}, ...inline(whole.slice(1, -1))));
    text = text.slice(found.index + whole.length);
  }
  return parts;
}

function linkOrPicture(whole) {
  const [, bang, label, target] = /^(!?)\[([^\]]*)\]\(([^)\s]+)\)$/.exec(whole);
  if (bang && !WEB.test(target) && !target.includes("..") && !target.includes(":")) {
    const src = "pictures/" + target.replace(/^\.?\//, "").split("/").map(encodeURIComponent).join("/");
    return el("img", { src, alt: label, title: label, loading: "lazy" });
  }
  if (UPLOAD.test(target) && !target.includes("..") && !target.includes(":")) { // a file you attached
    const href = target.replace(/^\.?\//, "").split("/").map(encodeURIComponent).join("/");
    return el("a", { href, download: "" }, label || target);
  }
  if (!WEB.test(target)) return label || target; // nothing else in the workspace is served
  return el("a", { href: target, target: "_blank", rel: "noopener noreferrer" }, label || target);
}

/** Markdown text as a list of block elements. */
function markdown(text) {
  const blocks = [], lines = text.replace(/\r\n/g, "\n").split("\n");
  let list = null, paragraph = [];
  const endParagraph = () => {
    if (paragraph.length) blocks.push(el("p", {}, ...inline(paragraph.join("\n"))));
    paragraph = [];
  };
  const endList = () => { list = null; };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    let found;
    if (line.startsWith("```")) {
      endParagraph(); endList();
      const code = [];
      while (++i < lines.length && !lines[i].startsWith("```")) code.push(lines[i]);
      blocks.push(el("pre", { tabIndex: 0 }, el("code", {}, code.join("\n"))));
    } else if ((found = /^(#{1,6})\s+(.*)$/.exec(line))) {
      endParagraph(); endList();
      blocks.push(el(`h${Math.min(found[1].length + 2, 6)}`, {}, ...inline(found[2]))); // under the page's own headings
    } else if ((found = /^\s*(?:([-*+])|(\d+)[.)])\s+(.*)$/.exec(line))) {
      endParagraph();
      const tag = found[1] ? "ul" : "ol";
      if (list?.tagName.toLowerCase() !== tag) blocks.push(list = el(tag));
      list.append(el("li", {}, ...inline(found[3])));
    } else if ((found = /^>\s?(.*)$/.exec(line))) {
      endParagraph(); endList();
      blocks.push(el("blockquote", {}, ...inline(found[1])));
    } else if (!line.trim()) {
      endParagraph(); endList();
    } else {
      endList();
      paragraph.push(line);
    }
  }
  endParagraph();
  return blocks;
}
