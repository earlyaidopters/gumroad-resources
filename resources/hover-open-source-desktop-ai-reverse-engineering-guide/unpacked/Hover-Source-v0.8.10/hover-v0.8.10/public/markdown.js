import MarkdownIt from "markdown-it";
import DOMPurify from "dompurify";

const markdown = new MarkdownIt({
  html: true,
  breaks: true,
  linkify: true,
}).disable("image");
// Recognize raw HTML as a separate token so URL detection cannot turn values
// inside a literal tag into links. Render every raw token as visible text.
for (const rule of ["html_inline", "html_block"])
  markdown.renderer.rules[rule] = (tokens, i) =>
    markdown.utils.escapeHtml(tokens[i].content);

export function renderMarkdown(text) {
  return DOMPurify.sanitize(markdown.render(String(text ?? "")), {
    ALLOWED_TAGS: [
      "p",
      "br",
      "hr",
      "strong",
      "em",
      "del",
      "blockquote",
      "pre",
      "code",
      "ul",
      "ol",
      "li",
      "a",
      "h1",
      "h2",
      "h3",
      "h4",
      "h5",
      "h6",
      "table",
      "thead",
      "tbody",
      "tr",
      "th",
      "td",
    ],
    ALLOWED_ATTR: ["href", "title", "start"],
    ALLOWED_URI_REGEXP: /^https?:\/\//i,
    ALLOW_DATA_ATTR: false,
    ALLOW_ARIA_ATTR: false,
  });
}
