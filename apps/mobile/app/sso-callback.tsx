import { Redirect } from "expo-router";

/** Landing route for the Google/Apple browser redirect (trynewclothes://sso-callback). */
export default function SSOCallback() {
  return <Redirect href="/" />;
}
