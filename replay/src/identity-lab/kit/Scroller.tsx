import { type ReactNode, useEffect, useRef, useState } from 'react';

interface Props {
  className: string;
  label: string;
  testid?: string;
  children: ReactNode;
}

/**
 * Place of a table that may be larger than it, in one direction or in the other. It takes the focus
 * only when it hides something: the arrows then move it.
 */
export function Scroller({ className, label, testid, children }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [cut, setCut] = useState(false);
  useEffect(() => {
    const element = box.current;
    if (!element) return undefined;
    // One pixel of tolerance: the sizes read here are rounded.
    const measure = () =>
      setCut(
        element.scrollWidth > element.clientWidth + 1 ||
          element.scrollHeight > element.clientHeight + 1,
      );
    const observer = new ResizeObserver(measure);
    for (const item of [element, ...element.children]) observer.observe(item);
    return () => observer.disconnect();
  }, []);
  return (
    <div
      ref={box}
      className={className}
      data-testid={testid}
      {...(cut && { tabIndex: 0, role: 'region', 'aria-label': label })}
    >
      {children}
    </div>
  );
}
