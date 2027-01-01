import { Fragment, type ReactNode } from "react";

interface MarkdownTextProps {
  text: string;
  className?: string;
  trailing?: ReactNode;
}

const INLINE_TOKEN =
  /(\*\*[^*\n]+\*\*|__[^_\n]+__|\*[^*\n]+\*|_[^_\n]+_|`[^`\n]+`)/g;

function renderInline(text: string, keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  let tokenIndex = 0;
  let match: RegExpExecArray | null;
  INLINE_TOKEN.lastIndex = 0;

  while ((match = INLINE_TOKEN.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    const key = `${keyPrefix}-${tokenIndex}`;
    tokenIndex += 1;

    if (token.startsWith("**") && token.endsWith("**")) {
      nodes.push(<strong key={key}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("__") && token.endsWith("__")) {
      nodes.push(<strong key={key}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(<code key={key}>{token.slice(1, -1)}</code>);
    } else {
      nodes.push(<em key={key}>{token.slice(1, -1)}</em>);
    }
    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }
  return nodes;
}

function renderParagraph(
  lines: string[],
  key: string,
  trailing?: ReactNode,
): ReactNode {
  const children: ReactNode[] = [];
  lines.forEach((line, index) => {
    if (index > 0) {
      children.push(<br key={`${key}-br-${index}`} />);
    }
    children.push(
      <Fragment key={`${key}-line-${index}`}>
        {renderInline(line, `${key}-${index}`)}
      </Fragment>,
    );
  });
  if (trailing) {
    children.push(<Fragment key={`${key}-trailing`}>{trailing}</Fragment>);
  }
  return <p key={key}>{children}</p>;
}

export function MarkdownText({ text, className, trailing }: MarkdownTextProps) {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  while (lines.length > 0 && !lines[lines.length - 1].trim()) {
    lines.pop();
  }

  const blocks: ReactNode[] = [];
  let index = 0;
  let blockKey = 0;

  const isUl = (line: string) => /^\s*[-*•]\s+/.test(line);
  const isOl = (line: string) => /^\s*\d+[.)]\s+/.test(line);
  const isHeading = (line: string) => /^#{1,4}\s+/.test(line);
  const isQuote = (line: string) => /^>\s?/.test(line);
  const isBlockStart = (line: string) =>
    isUl(line) || isOl(line) || isHeading(line) || isQuote(line);

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }

    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(line);
    if (headingMatch) {
      const level = Math.min(4, headingMatch[1].length + 1);
      const HeadingTag = `h${level}` as "h2" | "h3" | "h4";
      index += 1;
      const isLastBlock = index >= lines.length;
      blocks.push(
        <HeadingTag key={`heading-${blockKey}`}>
          {renderInline(headingMatch[2], `heading-${blockKey}`)}
          {isLastBlock ? trailing : null}
        </HeadingTag>,
      );
      blockKey += 1;
      continue;
    }

    if (isUl(line)) {
      const items: string[] = [];
      while (index < lines.length && isUl(lines[index])) {
        items.push(lines[index].replace(/^\s*[-*•]\s+/, ""));
        index += 1;
      }
      const isLastBlock = index >= lines.length;
      blocks.push(
        <ul key={`ul-${blockKey}`}>
          {items.map((item, itemIndex) => (
            <li key={`li-${blockKey}-${itemIndex}`}>
              {renderInline(item, `li-${blockKey}-${itemIndex}`)}
              {isLastBlock && itemIndex === items.length - 1 ? trailing : null}
            </li>
          ))}
        </ul>,
      );
      blockKey += 1;
      continue;
    }

    if (isOl(line)) {
      const items: string[] = [];
      while (index < lines.length && isOl(lines[index])) {
        items.push(lines[index].replace(/^\s*\d+[.)]\s+/, ""));
        index += 1;
      }
      const isLastBlock = index >= lines.length;
      blocks.push(
        <ol key={`ol-${blockKey}`}>
          {items.map((item, itemIndex) => (
            <li key={`oli-${blockKey}-${itemIndex}`}>
              {renderInline(item, `oli-${blockKey}-${itemIndex}`)}
              {isLastBlock && itemIndex === items.length - 1 ? trailing : null}
            </li>
          ))}
        </ol>,
      );
      blockKey += 1;
      continue;
    }

    if (isQuote(line)) {
      const quoteLines: string[] = [];
      while (index < lines.length && isQuote(lines[index])) {
        quoteLines.push(lines[index].replace(/^>\s?/, ""));
        index += 1;
      }
      const isLastBlock = index >= lines.length;
      blocks.push(
        <blockquote key={`quote-${blockKey}`}>
          {renderParagraph(
            quoteLines,
            `quote-${blockKey}`,
            isLastBlock ? trailing : undefined,
          )}
        </blockquote>,
      );
      blockKey += 1;
      continue;
    }

    const paragraphLines: string[] = [line];
    index += 1;
    while (
      index < lines.length &&
      lines[index].trim() &&
      !isBlockStart(lines[index])
    ) {
      paragraphLines.push(lines[index]);
      index += 1;
    }
    const isLastBlock = index >= lines.length;
    blocks.push(
      renderParagraph(
        paragraphLines,
        `p-${blockKey}`,
        isLastBlock ? trailing : undefined,
      ),
    );
    blockKey += 1;
  }

  return (
    <div className={className ? `markdown ${className}` : "markdown"} dir="auto">
      {blocks}
      {blocks.length === 0 ? trailing : null}
    </div>
  );
}
