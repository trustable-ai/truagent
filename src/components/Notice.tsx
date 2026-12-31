import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";

interface NoticeProps {
  title: string;
  children?: ReactNode;
  onRetry?: () => void;
}

/** What is shown in place of a result: nothing yet, or an error. */
const Notice = ({ title, children, onRetry }: NoticeProps) => (
  <div role={onRetry ? "alert" : undefined} className="max-w-prose py-12">
    <h2 className="text-lg font-semibold">{title}</h2>
    <div className="mt-2 space-y-3 text-muted-foreground">{children}</div>
    {onRetry && (
      <Button variant="outline" className="mt-4" onClick={onRetry}>
        Try again
      </Button>
    )}
  </div>
);

export default Notice;
