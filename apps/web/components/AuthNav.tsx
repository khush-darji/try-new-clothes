import { Show, SignInButton, UserButton } from "@clerk/nextjs";
import { clerkEnabled } from "@/lib/auth";

/** Sign-in button or avatar menu (with sign-out) in the top nav. Hidden when auth is disabled. */
export function AuthNav() {
  if (!clerkEnabled) return null;
  return (
    <>
      <Show when="signed-out">
        <SignInButton mode="redirect">
          <button className="btn">Sign in</button>
        </SignInButton>
      </Show>
      <Show when="signed-in">
        <UserButton />
      </Show>
    </>
  );
}
