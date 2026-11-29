"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { useLanguage } from "@/lib/i18n";

type InfoTooltipProps = {
  label: string;
  children: ReactNode;
};

export function InfoTooltip({ label, children }: InfoTooltipProps) {
  const { t } = useLanguage();
  const [open, setOpen] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [shift, setShift] = useState(0);
  const wrapRef = useRef<HTMLSpanElement | null>(null);
  const popRef = useRef<HTMLSpanElement | null>(null);
  const id = useId();

  useEffect(() => {
    if (!open) {
      return;
    }
    const place = () => {
      const wrapper = wrapRef.current;
      const popover = popRef.current;
      if (!wrapper || !popover) {
        return;
      }
      const margin = 8;
      const anchor = wrapper.getBoundingClientRect();
      const width = popover.offsetWidth;
      let left = anchor.left;
      if (left + width > window.innerWidth - margin) {
        left = window.innerWidth - margin - width;
      }
      if (left < margin) {
        left = margin;
      }
      setShift(Math.round(left - anchor.left));
    };
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [open]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onPointerDown = (event: PointerEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) {
        setOpen(false);
        setPinned(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        setPinned(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <span className="info-tooltip" ref={wrapRef} data-info-tooltip-wrapper>
      <button
        type="button"
        className="info-tooltip-trigger"
        data-info-tooltip
        aria-label={t("About: {topic}", { topic: label })}
        aria-expanded={open}
        aria-describedby={open ? id : undefined}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => {
          if (!pinned) {
            setOpen(false);
          }
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => {
          if (!pinned) {
            setOpen(false);
          }
        }}
        onClick={() => {
          const next = !open || !pinned;
          setPinned(next);
          setOpen(next);
        }}
      >
        <svg
          className="info-tooltip-icon"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <circle cx="12" cy="12" r="9" />
          <path d="M12 11v5" />
          <path d="M12 8h.01" />
        </svg>
      </button>
      {open ? (
        <span
          className="info-tooltip-popover"
          role="tooltip"
          id={id}
          ref={popRef}
          style={{ transform: `translateX(${shift}px)` }}
        >
          {children}
        </span>
      ) : null}
    </span>
  );
}
