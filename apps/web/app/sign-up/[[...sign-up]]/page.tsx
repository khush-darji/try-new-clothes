import { SignUp } from "@clerk/nextjs";
import { clerkEnabled } from "@/lib/auth";

export default function SignUpPage() {
  if (!clerkEnabled) return <p className="muted">Sign-up is disabled in this environment (dev mode).</p>;
  return (
    <div style={{ display: "flex", justifyContent: "center" }}>
      <SignUp />
    </div>
  );
}
