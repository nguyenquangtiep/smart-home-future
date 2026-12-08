interface Props {
  /** Compact mark for the top bar; the full wordmark for the sign-in page. */
  variant?: "compact" | "full";
}

/** Smart Home Future mark and name. The mark is decorative; the name carries the meaning. */
export function Brand({ variant = "compact" }: Props) {
  return (
    <span className={`brand brand--${variant}`}>
      <svg className="brand__mark" viewBox="0 0 32 32" aria-hidden="true" focusable="false">
        <rect width="32" height="32" rx="9" className="brand__tile" />
        <path d="M7 15.5 16 8l9 7.5V25a1 1 0 0 1-1 1h-5.5v-6h-5v6H8a1 1 0 0 1-1-1z" className="brand__house" />
        <circle cx="16" cy="18" r="2.2" className="brand__signal" />
      </svg>
      <span className="brand__text">
        <strong>Smart Home Future</strong>
        {variant === "full" && <span className="brand__tagline">Nhà thông minh · bản demo giả lập</span>}
      </span>
    </span>
  );
}
