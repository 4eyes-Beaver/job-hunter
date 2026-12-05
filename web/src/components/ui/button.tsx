import { cva, type VariantProps } from "class-variance-authority";
import type { ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/cn";

const button = cva(
  "inline-flex items-center justify-center gap-1.5 rounded-[7px] border text-sm font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-50",
  {
    variants: {
      variant: {
        default: "border-line-strong bg-card text-ink hover:bg-card-2",
        primary: "border-action bg-action text-action-ink hover:opacity-90",
        accept: "border-ok bg-ok text-ok-ink hover:opacity-90",
        ghost: "border-transparent bg-transparent text-dim hover:bg-card hover:text-ink",
        danger: "border-fail/60 bg-transparent text-fail hover:bg-fail/10",
      },
      size: { sm: "h-7 px-2 text-xs", md: "h-8 px-3", lg: "h-9 px-4 text-base" },
    },
    defaultVariants: { variant: "default", size: "md" },
  },
);

export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof button>;

export function Button({ className, variant, size, type = "button", ...props }: ButtonProps) {
  return <button type={type} className={cn(button({ variant, size }), className)} {...props} />;
}

export function Kbd({ children }: { children: string }) {
  return (
    <kbd className="rounded border border-line bg-card-2 px-1 font-mono text-xs leading-4 text-dim" aria-hidden>
      {children}
    </kbd>
  );
}
