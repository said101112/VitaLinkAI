import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

function baseProps(props: IconProps): IconProps {
  return {
    width: 18,
    height: 18,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round",
    strokeLinejoin: "round",
    "aria-hidden": true,
    focusable: false,
    ...props,
  };
}

export function MedicalCrossIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M9.5 3.5h5v6h6v5h-6v6h-5v-6h-6v-5h6z" />
    </svg>
  );
}

export function PlusIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M12 5v14M5 12h14" />
    </svg>
  );
}

export function PanelLeftIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <rect x="3" y="4" width="18" height="16" rx="2.5" />
      <path d="M9 4v16" />
    </svg>
  );
}

export function CloseIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  );
}

export function SendIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M12 19V5M6 11l6-6 6 6" />
    </svg>
  );
}

export function StopIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function CopyIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <rect x="9" y="9" width="11" height="11" rx="2" />
      <path d="M5 15V6a2 2 0 0 1 2-2h9" />
    </svg>
  );
}

export function CheckIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M5 12.5l4.5 4.5L19 7.5" />
    </svg>
  );
}

export function RefreshIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M20 11a8 8 0 1 0-2.34 5.66" />
      <path d="M20 4v7h-7" />
    </svg>
  );
}

export function FileTextIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M7 3h7l4 4v14H7z" />
      <path d="M14 3v4h4M10 12h5M10 16h5" />
    </svg>
  );
}

export function ChevronRightIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M9 6l6 6-6 6" />
    </svg>
  );
}

export function AlertIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M12 4l9 16H3z" />
      <path d="M12 10v4M12 17.2v.1" />
    </svg>
  );
}

export function SirenIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M7 17v-4a5 5 0 0 1 10 0v4" />
      <path d="M4 17h16v3H4zM12 4v2M5 8l1.5 1.5M19 8l-1.5 1.5" />
    </svg>
  );
}

export function ActivityIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M3 12h4l2.5-7 5 14 2.5-7h4" />
    </svg>
  );
}

export function InfoIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v5M12 8v.1" />
    </svg>
  );
}

export function DropletIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M12 3.5c3.2 4 5.5 6.7 5.5 9.8a5.5 5.5 0 0 1-11 0c0-3.1 2.3-5.8 5.5-9.8z" />
    </svg>
  );
}

export function WindIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M3 8h10a3 3 0 1 0-2.8-4M3 12h15a3 3 0 1 1-2.8 4M3 16h6" />
    </svg>
  );
}

export function HeartPulseIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M20.4 8.6a5.2 5.2 0 0 0-8.4-2 5.2 5.2 0 0 0-8.4 6.5L12 20l3.5-3.2" />
      <path d="M3.5 12.5h4l1.5-2.5 2.5 5 2-3h5" />
    </svg>
  );
}

export function FlameIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M12 21c3.5 0 6-2.3 6-5.6 0-4.1-4.2-5.6-4.2-9.4-2.6 1.4-4.2 3.7-4.2 6.2-1-1-1.5-2-1.6-3.2C6.8 10.5 6 12.6 6 15.4 6 18.7 8.5 21 12 21z" />
      <path d="M12 21c1.5 0 2.7-1.2 2.7-2.7 0-1.8-1.8-2.4-1.8-4.3-1.1.8-1.8 2-1.8 3.3-.5-.4-.8-.9-.9-1.5-.5.8-.9 1.7-.9 2.5 0 1.5 1.2 2.7 2.7 2.7z" />
    </svg>
  );
}

export function MicrophoneIcon(props: IconProps) {
  return <svg {...baseProps(props)}><rect x="9" y="3" width="6" height="12" rx="3" />
    <path d="M5 11v1a7 7 0 0 0 14 0v-1M12 19v3M8 22h8" /></svg>;
}

export function VolumeIcon(props: IconProps) {
  return <svg {...baseProps(props)}><path d="M3 9h4l5-4v14l-5-4H3zM16 9a4 4 0 0 1 0 6M19 6a8 8 0 0 1 0 12" /></svg>;
}
