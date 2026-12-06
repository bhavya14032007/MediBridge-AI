import React from 'react';
import { AlertBanner, Button } from './UI';

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  ErrorBoundaryState
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error.message || 'An unexpected rendering error occurred.',
    };
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="min-h-screen flex items-center justify-center bg-[var(--color-bg)] p-6">
          <div className="card-surface max-w-md w-full p-6 space-y-4">
            <AlertBanner
              type="danger"
              title="Application Recovery"
              message={this.state.message}
            />
            <Button
              variant="primary"
              onClick={() => {
                this.setState({ hasError: false, message: '' });
                window.location.reload();
              }}
            >
              Reload Console
            </Button>
          </div>
        </main>
      );
    }
    return this.props.children;
  }
}
