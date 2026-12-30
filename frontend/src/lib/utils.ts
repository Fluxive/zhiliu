type ClassValue = string | false | null | undefined | Record<string, boolean | null | undefined>;
export function cn(...classes: ClassValue[]) {
  return classes.flatMap((value) => {
    if (!value) return [];
    if (typeof value === "string") return [value];
    return Object.entries(value).filter(([, enabled]) => enabled).map(([name]) => name);
  }).join(" ");
}
