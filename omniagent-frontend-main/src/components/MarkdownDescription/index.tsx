import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface MarkdownDescriptionProps {
  children: string;
  className?: string;
}

export default function MarkdownDescription({
  children,
  className,
}: MarkdownDescriptionProps) {
  return (
    <div className={className}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          p: ({ children }) => <span>{children}</span>,
          a: ({ children, href }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="underline underline-offset-2 text-[#00B14F] dark:text-green-400 hover:text-green-800 dark:hover:text-green-200 transition-colors"
            >
              {children}
            </a>
          ),
          h1: ({ children }) => <strong>{children}</strong>,
          h2: ({ children }) => <strong>{children}</strong>,
          h3: ({ children }) => <strong>{children}</strong>,
          pre: ({ children }) => <span>{children}</span>,
          blockquote: ({ children }) => <span>{children}</span>,
          code: ({ children }) => (
            <code className="px-1 py-0.5 rounded bg-gray-100 dark:bg-gray-700 text-inherit text-[0.9em] font-mono">
              {children}
            </code>
          ),
          img: () => null,
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
