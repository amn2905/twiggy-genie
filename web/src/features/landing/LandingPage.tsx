import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ArrowRight,
  CheckCircle2,
  Clock,
  Compass,
  Lock,
  MessageSquare,
  ShieldCheck,
  Sparkles,
  Utensils,
} from "lucide-react";
import { BrandLogo } from "@/components/common/BrandLogo";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useAuthStore } from "@/stores/authStore";

const STEPS = [
  {
    icon: MessageSquare,
    title: "Tell Genie what you crave",
    body: "Ask naturally for spice level, cuisine, delivery ETA, or budget—no hunting through ten filter drawers.",
  },
  {
    icon: ShieldCheck,
    title: "Backend-verified safety checks",
    body: "Vegetarian, Jain, eggetarian, and allergen rules are enforced server-side before anything enters your cart.",
  },
  {
    icon: Lock,
    title: "Explicit preview & approval",
    body: "Review live totals, delivery fees, and separate budget or >₹2,000 confirmations before an order is ever placed.",
  },
  {
    icon: Clock,
    title: "Follow every stage live",
    body: "Track each order from placed through accepted, preparing, out for delivery, and delivered with full timestamps.",
  },
];

const BENEFITS = [
  {
    icon: Sparkles,
    title: "AI-powered food discovery",
    body: "Multi-turn conversations remember your context while inspecting real menus and live availability.",
  },
  {
    icon: ShieldCheck,
    title: "Dietary & allergen-aware ordering",
    body: "Unknown allergen metadata stays visibly flagged as unknown and is never assumed safe.",
  },
  {
    icon: Compass,
    title: "Direct restaurant discovery",
    body: "Browse menus across six cities with server-side filters for cuisine, rating, price band, open status, and ETA.",
  },
  {
    icon: CheckCircle2,
    title: "Simple, trustworthy checkout",
    body: "Single-use expiring confirmations and independent server-recorded approvals prevent surprise charges.",
  },
];

export function LandingPage() {
  const isAuth = useAuthStore((s) => s.isAuthenticated());

  return (
    <div className="min-h-screen bg-cream text-ink">
      <header className="sticky top-0 z-30 border-b border-line/80 bg-cream/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link to="/">
            <BrandLogo size="sm" />
          </Link>
          <div className="flex items-center gap-2.5">
            {isAuth ? (
              <Button asChild size="sm">
                <Link to="/genie">Open Genie</Link>
              </Button>
            ) : (
              <>
                <Button asChild variant="ghost" size="sm">
                  <Link to="/login">Sign in</Link>
                </Button>
                <Button asChild size="sm">
                  <Link to="/register">Start ordering</Link>
                </Button>
              </>
            )}
          </div>
        </div>
      </header>

      <main>
        {/* Hero */}
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-4 pb-16 pt-12 sm:px-6 lg:grid-cols-2 lg:pt-20">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4 }}
            className="space-y-6"
          >
            <Badge className="px-3 py-1">
              <Sparkles className="h-3.5 w-3.5" />
              AI-native food ordering with server-verified safety
            </Badge>
            <h1 className="text-4xl font-extrabold tracking-tight text-ink sm:text-5xl lg:text-[3.4rem] lg:leading-[1.08]">
              Your cravings.
              <br />
              Your Genie.
              <br />
              <span className="text-brand-600">Your food.</span>
            </h1>
            <p className="max-w-lg text-lg text-ink-muted leading-relaxed">
              Discover food, find your favourites, and order effortlessly with your personal AI food assistant.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Button asChild size="lg">
                <Link to={isAuth ? "/genie" : "/register"}>
                  Start ordering
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
              <Button asChild variant="outline" size="lg">
                <Link to={isAuth ? "/restaurants" : "/login"}>Explore restaurants</Link>
              </Button>
            </div>
            <div className="flex flex-wrap gap-x-6 gap-y-2 pt-2 text-sm text-ink-muted">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-success" />
                Real menus & live pricing
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-success" />
                Strict allergen guardrails
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-success" />
                Always asks before placing
              </span>
            </div>
          </motion.div>

          {/* Designed illustrative UI composition (no fake restaurant inventory) */}
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.08 }}
            className="relative"
          >
            <div className="rounded-3xl border border-line bg-surface p-5 shadow-card sm:p-6">
              <div className="mb-4 flex items-center justify-between border-b border-line pb-3">
                <div className="flex items-center gap-2">
                  <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-100 text-brand-600">
                    <Sparkles className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-ink">Genie Assistant</div>
                    <div className="text-xs text-ink-muted">Connected via MCP tools</div>
                  </div>
                </div>
                <Badge variant="success">Guardrails active</Badge>
              </div>

              <div className="space-y-3">
                <div className="ml-auto max-w-[85%] rounded-2xl rounded-tr-md bg-brand-500 px-4 py-2.5 text-sm text-white">
                  Order something spicy under ₹300 that arrives within 30 minutes, no peanuts, I am vegetarian.
                </div>
                <div className="rounded-2xl border border-line bg-cream/70 p-3 text-xs text-ink-muted space-y-1.5">
                  <div className="font-semibold text-ink flex items-center gap-1.5">
                    <Utensils className="h-3.5 w-3.5 text-brand-600" />
                    Workflow steps executed live
                  </div>
                  <div className="flex items-center justify-between">
                    <span>1. Search open restaurants matching filters</span>
                    <Badge variant="neutral">search_restaurants</Badge>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>2. Inspect vegetarian & peanut-free menu</span>
                    <Badge variant="neutral">get_menu</Badge>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>3. Generate preview & wait for confirmation</span>
                    <Badge variant="neutral">preview_order</Badge>
                  </div>
                </div>
                <div className="max-w-[90%] rounded-2xl rounded-tl-md border border-line bg-surface px-4 py-2.5 text-sm text-ink">
                  Every dish is checked against your saved profile before entering your cart. Sign in to browse live restaurants and menus.
                </div>
              </div>
            </div>
          </motion.div>
        </section>

        {/* How it works */}
        <section className="border-y border-line bg-surface py-16">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <div className="mb-10 max-w-xl">
              <p className="text-sm font-semibold text-brand-600">How Twiggy Genie works</p>
              <h2 className="mt-1 text-3xl font-bold tracking-tight text-ink">
                From craving to doorstep, with zero guesswork
              </h2>
            </div>
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((step, idx) => (
                <div key={step.title} className="rounded-2xl border border-line bg-cream/50 p-5">
                  <div className="mb-4 flex items-center justify-between">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-100 text-brand-600">
                      <step.icon className="h-5 w-5" />
                    </div>
                    <span className="text-xs font-bold text-ink-subtle">0{idx + 1}</span>
                  </div>
                  <h3 className="text-base font-semibold text-ink">{step.title}</h3>
                  <p className="mt-1.5 text-sm text-ink-muted leading-relaxed">{step.body}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Why use Twiggy Genie */}
        <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <div className="mb-10 max-w-xl">
            <p className="text-sm font-semibold text-brand-600">Why Twiggy Genie</p>
            <h2 className="mt-1 text-3xl font-bold tracking-tight text-ink">
              Built for safety, clarity, and speed
            </h2>
          </div>
          <div className="grid gap-5 md:grid-cols-2">
            {BENEFITS.map((item) => (
              <div
                key={item.title}
                className="flex gap-4 rounded-2xl border border-line bg-surface p-6 shadow-soft"
              >
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                  <item.icon className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-base font-semibold text-ink">{item.title}</h3>
                  <p className="mt-1 text-sm text-ink-muted leading-relaxed">{item.body}</p>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Final CTA */}
        <section className="mx-auto max-w-6xl px-4 pb-20 sm:px-6">
          <div className="rounded-3xl bg-brand-500 px-6 py-12 text-center text-white shadow-card sm:px-12">
            <h2 className="text-3xl font-bold tracking-tight">Ready to order smarter?</h2>
            <p className="mx-auto mt-2 max-w-xl text-brand-50">
              Create your profile in under a minute and explore live restaurants with dietary protection built right in.
            </p>
            <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
              <Button
                asChild
                size="lg"
                className="bg-white text-brand-700 hover:bg-brand-50"
              >
                <Link to={isAuth ? "/genie" : "/register"}>Start ordering</Link>
              </Button>
              <Button
                asChild
                size="lg"
                variant="outline"
                className="border-white/40 bg-transparent text-white hover:bg-white/10"
              >
                <Link to={isAuth ? "/restaurants" : "/login"}>Explore restaurants</Link>
              </Button>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-line bg-surface py-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-4 text-sm text-ink-muted sm:flex-row sm:px-6">
          <BrandLogo size="sm" />
          <div className="flex items-center gap-6">
            <Link to="/login" className="hover:text-ink">Sign in</Link>
            <Link to="/register" className="hover:text-ink">Register</Link>
            <Link to="/restaurants" className="hover:text-ink">Restaurants</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
