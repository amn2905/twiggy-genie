import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, KeyRound, Loader2, LogOut, ShieldCheck, Trash2 } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { AppHeader } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { authApi } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";
import { PreferencesSection } from "@/features/profile/PreferencesSection";
import { useAuthStore } from "@/stores/authStore";
import { useGenieStore } from "@/stores/genieStore";
import { dietLabel, formatDateTime, formatInr } from "@/lib/utils";

export function SettingsPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const clearSession = useAuthStore((s) => s.clearSession);
  const resetForNewChat = useGenieStore((s) => s.resetForNewChat);

  const [label, setLabel] = useState("");
  const [issuedOnceToken, setIssuedOnceToken] = useState<string | null>(null);

  const tokensQuery = useQuery({
    queryKey: ["mcp-tokens"],
    queryFn: authApi.listMcpTokens,
  });

  const createMutation = useMutation({
    mutationFn: (tokLabel: string) =>
      authApi.createMcpToken({
        label: tokLabel,
        expires_in_days: 30,
        scopes: ["mcp:read", "mcp:order"],
      }),
    onSuccess: (res) => {
      setLabel("");
      // Held only in React component state for immediate copy — never persisted in browser storage!
      setIssuedOnceToken(res.token);
      qc.invalidateQueries({ queryKey: ["mcp-tokens"] });
      toast.success("External MCP token created");
    },
    onError: (err) => {
      toast.error(err instanceof ApiClientError ? err.message : "Could not create token.");
    },
  });

  const revokeMutation = useMutation({
    mutationFn: (tokenId: string) => authApi.revokeMcpToken(tokenId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["mcp-tokens"] });
      toast.success("Token revoked");
    },
    onError: (err) => {
      toast.error(err instanceof ApiClientError ? err.message : "Could not revoke token.");
    },
  });

  async function handleLogout() {
    try {
      await authApi.logout();
    } catch {
      // Ignore already expired session
    }
    clearSession();
    resetForNewChat();
    qc.clear();
    navigate("/login", { replace: true });
  }

  return (
    <div className="min-h-screen bg-cream">
      <AppHeader />
      <main className="mx-auto max-w-3xl px-4 py-8 sm:px-6 space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">Settings</h1>
          <p className="mt-1 text-sm text-ink-muted">
            Manage your session and optional tokens for external MCP assistants.
          </p>
        </div>

        <Card className="border-line">
          <CardHeader>
            <CardTitle>Active safety summary</CardTitle>
            <CardDescription>Synced directly from your authenticated profile.</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 text-sm sm:grid-cols-3">
            <div className="rounded-xl bg-cream/70 p-3">
              <p className="text-xs text-ink-muted">Diet</p>
              <p className="font-semibold text-ink">{dietLabel(user?.profile.diet)}</p>
            </div>
            <div className="rounded-xl bg-cream/70 p-3">
              <p className="text-xs text-ink-muted">Default budget</p>
              <p className="font-semibold text-ink">
                {user?.profile.default_budget ? formatInr(user.profile.default_budget) : "Not set"}
              </p>
            </div>
            <div className="rounded-xl bg-cream/70 p-3">
              <p className="text-xs text-ink-muted">Excluded allergens</p>
              <p className="font-semibold text-ink">
                {user?.profile.allergens.length
                  ? user.profile.allergens.join(", ")
                  : "None saved"}
              </p>
            </div>
          </CardContent>
        </Card>

        <PreferencesSection />

        <Card className="border-line">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-5 w-5 text-brand-600" />
              External MCP client tokens
            </CardTitle>
            <CardDescription>
              Create revocable bearer tokens to connect external clients (like Cursor or Claude Desktop) to the Twiggy MCP Server. Raw tokens are shown once and never stored by this web app.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <form
              className="flex flex-wrap gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (label.trim()) createMutation.mutate(label.trim());
              }}
            >
              <div className="flex-1 min-w-[200px]">
                <Label htmlFor="mcp-token-label" className="sr-only">
                  Token label
                </Label>
                <Input
                  id="mcp-token-label"
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  placeholder="e.g., Cursor Desktop"
                  maxLength={100}
                />
              </div>
              <Button type="submit" disabled={!label.trim() || createMutation.isPending}>
                {createMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Issue token
              </Button>
            </form>

            {tokensQuery.isLoading ? (
              <Skeleton className="h-20 w-full" />
            ) : (tokensQuery.data ?? []).length === 0 ? (
              <p className="text-xs text-ink-muted">No external MCP tokens issued yet.</p>
            ) : (
              <ul className="divide-y divide-line rounded-xl border border-line">
                {(tokensQuery.data ?? []).map((tok) => (
                  <li
                    key={tok.id}
                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
                  >
                    <div className="space-y-0.5">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-ink">{tok.label}</span>
                        <Badge variant={tok.revoked_at ? "danger" : "success"}>
                          {tok.revoked_at ? "Revoked" : "Active"}
                        </Badge>
                      </div>
                      <p className="text-ink-muted">
                        Prefix: <code>{tok.token_prefix}…</code> · Expires {formatDateTime(tok.expires_at)}
                      </p>
                    </div>
                    {!tok.revoked_at ? (
                      <Button
                        variant="outline"
                        size="sm"
                        className="text-danger border-red-200 hover:bg-red-50"
                        onClick={() => revokeMutation.mutate(tok.id)}
                        disabled={revokeMutation.isPending}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Revoke
                      </Button>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card className="border-line">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-success" />
              Session control
            </CardTitle>
            <CardDescription>
              Signing out revokes your active JWT on the server immediately.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button variant="outline" onClick={handleLogout}>
              <LogOut className="h-4 w-4" />
              Sign out of this session
            </Button>
          </CardContent>
        </Card>

        <Dialog
          open={Boolean(issuedOnceToken)}
          onOpenChange={(open) => {
            if (!open) setIssuedOnceToken(null);
          }}
        >
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Copy your new MCP token</DialogTitle>
              <DialogDescription>
                This token is shown exactly once and is never saved in your browser or database.
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-4">
              <div className="rounded-xl border border-line bg-cream p-3 font-mono text-xs break-all text-ink">
                {issuedOnceToken}
              </div>
              <div className="flex justify-end gap-2">
                <Button
                  variant="secondary"
                  onClick={async () => {
                    if (!issuedOnceToken) return;
                    await navigator.clipboard.writeText(issuedOnceToken);
                    toast.success("Copied to clipboard");
                  }}
                >
                  <Copy className="h-4 w-4" />
                  Copy token
                </Button>
                <Button onClick={() => setIssuedOnceToken(null)}>Done</Button>
              </div>
            </div>
          </DialogContent>
        </Dialog>
      </main>
    </div>
  );
}
