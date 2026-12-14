import { Component, type ReactNode } from "react";

/** Keeps one broken page from blanking the whole app; the sidebar stays usable. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  render() {
    if (this.state.error)
      return (
        <div role="alert" className="card border-red-200 bg-red-50 text-sm text-red-800">
          This page failed to render: {this.state.error.message}. Pick another page or reload.
        </div>
      );
    return this.props.children;
  }
}
