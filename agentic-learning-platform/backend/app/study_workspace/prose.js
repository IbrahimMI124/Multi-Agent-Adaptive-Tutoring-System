// Render the lesson's Markdown subset with text nodes. Model text never becomes HTML.
export function prose(text) {
  const root = document.createElement("div");
  root.className = "prose";
  const lines = String(text ?? "").replace(/\r/g, "").split("\n");
  let paragraph = [];
  let list;
  let code;
  const inline = (element, value) => {
    const tokens = value.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
    for (const token of tokens) {
      if (token.startsWith("**") && token.endsWith("**") && token.length > 4) {
        const strong = document.createElement("strong");
        strong.textContent = token.slice(2, -2);
        element.append(strong);
      } else if (token.startsWith("`") && token.endsWith("`") && token.length > 2) {
        const literal = document.createElement("code");
        literal.textContent = token.slice(1, -1);
        element.append(literal);
      } else {
        element.append(document.createTextNode(token));
      }
    }
  };
  const block = (tag, value) => {
    const element = document.createElement(tag);
    inline(element, value);
    root.append(element);
  };
  const flush = () => {
    if (paragraph.length) block("p", paragraph.join(" "));
    paragraph = [];
  };
  for (const line of lines) {
    if (line.startsWith("```")) {
      flush();
      list = undefined;
      if (code) {
        code = undefined;
      } else {
        const pre = document.createElement("pre");
        code = document.createElement("code");
        pre.append(code);
        root.append(pre);
      }
      continue;
    }
    if (code) {
      code.append(document.createTextNode(line + "\n"));
      continue;
    }
    const heading = line.match(/^#{1,6}\s+(.+)/);
    const bullet = line.match(/^\s*([-*]|\d+\.)\s+(.+)/);
    if (!line.trim()) {
      flush();
      list = undefined;
    } else if (bullet) {
      flush();
      const tag = bullet[1].endsWith(".") ? "OL" : "UL";
      if (list?.tagName !== tag) {
        list = document.createElement(tag);
        root.append(list);
      }
      const item = document.createElement("li");
      inline(item, bullet[2]);
      list.append(item);
    } else if (heading || line.startsWith("> ")) {
      flush();
      list = undefined;
      block(heading ? "h3" : "blockquote", heading?.[1] ?? line.slice(2));
    } else {
      list = undefined;
      paragraph.push(line);
    }
  }
  flush();
  return root;
}
