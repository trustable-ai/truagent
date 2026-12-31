import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Run } from "@/lib/agents";
import { formatTime } from "@/lib/agents";

/**
 * One saved result. The content comes from external sites: react-markdown
 * shows raw HTML as text and drops unsafe links, so do not add rehype-raw here.
 */
const RunContent = ({ run }: { run: Run }) => (
  <article className="min-w-0">
    <header className="mb-6">
      <h2 className="text-2xl font-semibold tracking-tight">
        {run.title || (run.status === "failed" ? "This run failed" : "Result")}
      </h2>
      <time dateTime={run.time} className="mt-1 block text-sm text-muted-foreground">
        {formatTime(run.time)}
      </time>
    </header>
    {run.status === "failed" ? (
      <p className="whitespace-pre-wrap break-words rounded-md border border-destructive/40 bg-destructive/5 p-4 text-sm">
        {run.error}
      </p>
    ) : (
      <div className="prose max-w-prose break-words prose-headings:font-semibold prose-h2:text-lg prose-a:text-foreground prose-a:underline-offset-4 hover:prose-a:text-primary">
        <Markdown
          remarkPlugins={[remarkGfm]}
          components={{
            a: ({ href, children }) => (
              <a href={href} target="_blank" rel="noopener noreferrer">
                {children}
              </a>
            ),
            img: ({ src, alt }) => (
              <img src={src} alt={alt ?? ""} loading="lazy" referrerPolicy="no-referrer" />
            ),
          }}
        >
          {run.content}
        </Markdown>
      </div>
    )}
  </article>
);

export default RunContent;
