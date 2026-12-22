import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatInr(amount: number | string | null | undefined): string {
  if (amount === null || amount === undefined) return "₹0";
  const num = Number(amount);
  if (!Number.isFinite(num)) return "₹0";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(num);
}

export function formatRating(rating: number | string | null | undefined): string {
  const num = Number(rating);
  if (!Number.isFinite(num)) return "—";
  return num.toFixed(1);
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(d);
}

export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const diffSec = Math.round((Date.now() - d.getTime()) / 1000);
  if (diffSec < 60) return "just now";
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return new Intl.DateTimeFormat("en-IN", { month: "short", day: "numeric" }).format(d);
}

export function priceBandLabel(band: number): string {
  return "₹".repeat(Math.max(1, Math.min(4, band)));
}

export function dietLabel(diet: string | null | undefined): string {
  switch (diet) {
    case "veg":
      return "Vegetarian";
    case "nonveg":
      return "Non-vegetarian";
    case "jain":
      return "Jain";
    case "eggetarian":
      return "Eggetarian";
    case "egg":
      return "Egg";
    default:
      return "Unknown";
  }
}

export function allergenLabel(token: string): string {
  return token
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function isJwtExpired(expiresAt: string | null): boolean {
  if (!expiresAt) return true;
  const ms = new Date(expiresAt).getTime();
  if (Number.isNaN(ms)) return true;
  return Date.now() >= ms - 5_000;
}

export const KNOWN_CITIES = [
  "Bengaluru",
  "Chennai",
  "Delhi",
  "Hyderabad",
  "Mumbai",
  "Pune",
] as const;

export const KNOWN_CUISINES = [
  "Biryani",
  "Chinese",
  "Desserts",
  "Healthy",
  "North Indian",
  "Seafood",
  "South Indian",
  "Street Food",
] as const;

export const KNOWN_ALLERGENS = [
  { value: "peanut", label: "Peanuts" },
  { value: "tree_nut", label: "Tree nuts" },
  { value: "dairy", label: "Dairy / Milk" },
  { value: "gluten", label: "Gluten / Wheat" },
  { value: "soy", label: "Soy" },
  { value: "egg", label: "Egg" },
  { value: "shellfish", label: "Shellfish" },
] as const;

export const DIET_OPTIONS = [
  { value: "veg", label: "Vegetarian", hint: "Plant-based & dairy only" },
  { value: "jain", label: "Jain", hint: "Strict Jain-friendly dishes only" },
  { value: "eggetarian", label: "Eggetarian", hint: "Vegetarian plus egg dishes" },
  { value: "nonveg", label: "Non-vegetarian", hint: "All diets permitted" },
] as const;
