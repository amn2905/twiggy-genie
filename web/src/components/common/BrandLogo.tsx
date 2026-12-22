import { cn } from "@/lib/utils";

export function BrandLogo({
  size = "md",
  className,
}: {
  size?: "sm" | "md" | "lg";
  className?: string;
}) {
  const iconBox =
    size === "sm" ? "h-8 w-8 rounded-lg" : size === "lg" ? "h-11 w-11 rounded-2xl" : "h-9 w-9 rounded-xl";
  const textClass =
    size === "sm" ? "text-base" : size === "lg" ? "text-2xl" : "text-lg";

  return (
    <span className={cn("inline-flex items-center gap-2.5 select-none", className)}>
      <span
        className={cn(
          "inline-flex items-center justify-center bg-brand-500 text-white shadow-sm",
          iconBox,
        )}
        aria-hidden="true"
      >
        <svg viewBox="0 0 32 32" className="h-[68%] w-[68%]" fill="none">
          <path
            d="M7 21.5C7 16.2533 11.0294 12 16 12C20.9706 12 25 16.2533 25 21.5H7Z"
            fill="#FFF9F2"
          />
          <rect x="5" y="22.8" width="22" height="2.6" rx="1.3" fill="#FFF9F2" />
          <path
            d="M16 4.5L17.3 7.7L20.5 9L17.3 10.3L16 13.5L14.7 10.3L11.5 9L14.7 7.7L16 4.5Z"
            fill="#FFEDD5"
          />
        </svg>
      </span>
      <span className={cn("font-bold tracking-tight text-ink", textClass)}>
        Twiggy <span className="text-brand-600">Genie</span>
      </span>
    </span>
  );
}
