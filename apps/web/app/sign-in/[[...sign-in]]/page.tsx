import { SignIn } from "@clerk/nextjs";
import { clerkEnabled } from "@/lib/auth";

export default function SignInPage() {
  if (!clerkEnabled) return <p className="muted">Sign-in is disabled in this environment (dev mode).</p>;
  return (
    <div style={{ display: "flex", justifyContent: "center" }}>
      <SignIn />
    </div>
  );
}
