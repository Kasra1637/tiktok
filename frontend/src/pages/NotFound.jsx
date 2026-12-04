import { Link } from "react-router-dom";
import { Compass } from "lucide-react";
import PageFrame from "../components/PageFrame";
import PageHeader from "../components/PageHeader";
import { Button } from "../components/ui/button";

/**
 * The authenticated app's answer to an address that names nothing (ADR 0392).
 * Before this page an unknown path rendered the shell with an empty stage, so
 * a stale bookmark or a mistyped link looked like a broken app.
 */
export default function NotFound() {
  return (
    <PageFrame className="space-y-6">
      <PageHeader
        icon={Compass}
        title="Page not found"
        description="That address doesn't lead anywhere in HookForge."
        data-testid="not-found"
      />
      <div className="flex flex-wrap gap-3">
        <Button variant="accent" asChild>
          <Link to="/dashboard">Go to Dashboard</Link>
        </Button>
        <Button variant="secondary" asChild>
          <Link to="/history">Open History</Link>
        </Button>
      </div>
    </PageFrame>
  );
}
