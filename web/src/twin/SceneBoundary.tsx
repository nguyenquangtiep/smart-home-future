import { Component, type ReactNode } from "react";

interface Props {
  children: ReactNode;
  /** Called once when the 3D scene throws, so the page can switch to the 2D plan for good. */
  onFailure: () => void;
}

interface State {
  failed: boolean;
}

/**
 * Keeps a WebGL or three.js error inside the 3D area. Without this boundary an exception while
 * creating the canvas would unmount the whole page, including the 2D plan and the controls.
 */
export class SceneBoundary extends Component<Props, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(): void {
    this.props.onFailure();
  }

  render(): ReactNode {
    return this.state.failed ? null : this.props.children;
  }
}
