import type { ComponentProps } from "react";

const VARIANTS = {
  primary: "bg-foreground text-background hover:opacity-85",
  secondary: "border border-control hover:bg-panel",
  danger: "border border-danger text-danger hover:bg-panel",
  quiet: "text-muted underline-offset-4 hover:text-foreground hover:underline",
} as const;

export type ButtonVariant = keyof typeof VARIANTS;

export function buttonClass(variant: ButtonVariant = "primary"): string {
  const space = variant === "quiet" ? "px-1" : "px-4";
  return `inline-flex min-h-10 items-center justify-center rounded-md ${space} text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]}`;
}

interface ButtonProps extends Omit<ComponentProps<"button">, "className"> {
  variant?: ButtonVariant;
}

export function Button({ variant, type = "button", ...props }: ButtonProps) {
  return <button {...props} type={type} className={buttonClass(variant)} />;
}
