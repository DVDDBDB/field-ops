import { Component } from "react";

export class RouteErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }
  static getDerivedStateFromError(error) {
    return { error };
  }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div data-testid="route-error" className="fp-card mx-auto mt-10 max-w-lg p-8 text-center">
        <p className="font-semibold">This page hit a problem.</p>
        <p className="mt-1 text-sm text-muted-foreground">{String(this.state.error.message || this.state.error)}</p>
        <button className="mt-4 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground" onClick={() => this.setState({ error: null })} data-testid="route-error-retry">
          Try again
        </button>
      </div>
    );
  }
}
