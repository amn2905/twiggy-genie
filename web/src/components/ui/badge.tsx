import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium transition-colors",
  {
    variants: {
      variant: {
        default: "bg-brand-100 text-brand-700",
        neutral: "bg-cream text-ink-muted border border-line",
        success: "bg-green-50 text-green-700 border border-green-200",
        danger: "bg-red-50 text-red-700 border border-red-200",
        warning: "bg-amber-50 text-amber-800 border border-amber-200",
        info: "bg-sky-50 text-sky-700 border border-sky-200",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
