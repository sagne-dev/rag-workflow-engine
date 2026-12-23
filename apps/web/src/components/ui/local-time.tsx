"use client";

import { useSyncExternalStore } from "react";

const never = () => () => {};

/** A time in the visitor's own time zone and language, which the server does not know. */
export function LocalTime({ value }: { value: string }) {
  const text = useSyncExternalStore(
    never,
    () => new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }),
    () => `${value.slice(0, 16).replace("T", " ")} UTC`,
  );
  return <time dateTime={value}>{text}</time>;
}
