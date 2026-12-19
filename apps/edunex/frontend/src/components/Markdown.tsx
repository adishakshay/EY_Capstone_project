/**
 * Safe minimal Markdown renderer for assistant answers.
 *
 * No new dependencies and NO raw HTML: content is parsed into React
 * elements, so model output (or a prompt-injection attempt containing
 * markup) can never inject scripts. Supports the subset Gemini is told
 * to produce: headings, bold/italic, inline code, fenced code blocks,
 * bullet/ordered lists, blockquotes, rules, pipe tables and http(s)
 * links only.
 */

import React from "react"

const INLINE =
  /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\*[^*\n]+\*)|(\[[^\]\n]+\]\((https?:\/\/[^\s)]+)\))/g

function renderInline(text: string, prefix: string): React.ReactNode[] {
  const out: React.ReactNode[] = []
  let last = 0
  let k = 0
  let m: RegExpExecArray | null
  INLINE.lastIndex = 0
  while ((m = INLINE.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index))
    const tok = m[0]
    const key = `${prefix}-i${k++}`
    if (m[1]) {
      out.push(
        <code key={key} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">
          {tok.slice(1, -1)}
        </code>,
      )
    } else if (m[2]) {
      out.push(<strong key={key}>{tok.slice(2, -2)}</strong>)
    } else if (m[3]) {
      out.push(<em key={key}>{tok.slice(1, -1)}</em>)
    } else if (m[4]) {
      const label = tok.slice(1, tok.indexOf("]"))
      out.push(
        <a key={key} href={m[5]} target="_blank" rel="noopener noreferrer"
           className="text-primary underline underline-offset-2">
          {label}
        </a>,
      )
    }
    last = m.index + tok.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

const BULLET = /^\s*[-*•]\s+/
const ORDERED = /^\s*\d+[.)]\s+/
const HEADING = /^(#{1,4})\s+(.*)$/
const RULE = /^\s*([-*_])\s*(\1\s*){2,}$/
const QUOTE = /^\s*>\s?/

function splitRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((c) => c.trim())
}

export default function Markdown({ text }: { text?: string | null }) {
  // Defensive: an undefined/null answer must render as empty content,
  // never crash the React tree (a crash blanks the whole page).
  const lines = (text ?? "").replace(/\r\n/g, "\n").split("\n")
  const blocks: React.ReactNode[] = []
  let i = 0
  let key = 0

  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) {
      i++
      continue
    }

    // fenced code block
    if (line.trim().startsWith("```")) {
      const buf: string[] = []
      i++
      while (i < lines.length && !lines[i].trim().startsWith("```")) buf.push(lines[i++])
      i++ // closing fence
      blocks.push(
        <pre key={key++} className="overflow-x-auto rounded-md bg-muted p-3 font-mono text-xs">
          <code>{buf.join("\n")}</code>
        </pre>,
      )
      continue
    }

    // heading
    const h = HEADING.exec(line)
    if (h) {
      const level = Math.min(h[1].length, 4) as 1 | 2 | 3 | 4
      const Tag = `h${level}` as "h1" | "h2" | "h3" | "h4"
      const cls =
        level === 1
          ? "text-lg font-semibold"
          : level === 2
            ? "text-base font-semibold"
            : "text-sm font-semibold"
      blocks.push(
        <Tag key={key++} className={`${cls} leading-snug`}>
          {renderInline(h[2], `h${key}`)}
        </Tag>,
      )
      i++
      continue
    }

    // horizontal rule
    if (RULE.test(line)) {
      blocks.push(<hr key={key++} className="my-3 border-border" />)
      i++
      continue
    }

    // blockquote
    if (QUOTE.test(line)) {
      const buf: string[] = []
      while (i < lines.length && QUOTE.test(lines[i])) {
        buf.push(lines[i++].replace(QUOTE, ""))
      }
      blocks.push(
        <blockquote key={key++} className="border-l-2 border-primary/40 pl-3 text-muted-foreground">
          {renderInline(buf.join(" "), `q${key}`)}
        </blockquote>,
      )
      continue
    }

    // unordered list
    if (BULLET.test(line)) {
      const items: string[] = []
      while (i < lines.length && BULLET.test(lines[i])) {
        items.push(lines[i++].replace(BULLET, ""))
      }
      blocks.push(
        <ul key={key++} className="ml-5 list-disc space-y-1">
          {items.map((it, j) => (
            <li key={j}>{renderInline(it, `ul${key}-${j}`)}</li>
          ))}
        </ul>,
      )
      continue
    }

    // ordered list
    if (ORDERED.test(line)) {
      const items: string[] = []
      while (i < lines.length && ORDERED.test(lines[i])) {
        items.push(lines[i++].replace(ORDERED, ""))
      }
      blocks.push(
        <ol key={key++} className="ml-5 list-decimal space-y-1">
          {items.map((it, j) => (
            <li key={j}>{renderInline(it, `ol${key}-${j}`)}</li>
          ))}
        </ol>,
      )
      continue
    }

    // pipe table (header row + |---| separator)
    if (
      line.trim().startsWith("|") &&
      i + 1 < lines.length &&
      /^\s*\|?[\s:|-]+\|?\s*$/.test(lines[i + 1]) &&
      lines[i + 1].includes("-")
    ) {
      const header = splitRow(line)
      i += 2
      const rows: string[][] = []
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(splitRow(lines[i++]))
      }
      blocks.push(
        <div key={key++} className="my-1 overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b">
                {header.map((c, j) => (
                  <th key={j} className="px-2 py-1 text-left font-medium">
                    {renderInline(c, `th${key}-${j}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, j) => (
                <tr key={j} className="border-b last:border-0">
                  {r.map((c, l) => (
                    <td key={l} className="px-2 py-1">
                      {renderInline(c, `td${key}-${j}-${l}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    // paragraph (stop at blank line or any block starter)
    const buf: string[] = []
    while (
      i < lines.length &&
      lines[i].trim() &&
      !BULLET.test(lines[i]) &&
      !ORDERED.test(lines[i]) &&
      !HEADING.test(lines[i]) &&
      !RULE.test(lines[i]) &&
      !QUOTE.test(lines[i]) &&
      !lines[i].trim().startsWith("```") &&
      !lines[i].trim().startsWith("|")
    ) {
      buf.push(lines[i++])
    }
    if (buf.length) {
      blocks.push(
        <p key={key++} className="leading-relaxed">
          {renderInline(buf.join(" "), `p${key}`)}
        </p>,
      )
      continue
    }

    // fallback for an unmatched single line
    blocks.push(
      <p key={key++} className="leading-relaxed">
        {renderInline(line, `p${key}`)}
      </p>,
    )
    i++
  }

  return <div className="space-y-2 text-sm">{blocks}</div>
}
