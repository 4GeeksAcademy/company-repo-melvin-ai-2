"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const INCIDENTS_URL =
  process.env.NEXT_PUBLIC_INCIDENTS_URL || "http://localhost:3102/incidents";
const TALENT_URL =
  process.env.NEXT_PUBLIC_TALENT_URL || "http://localhost:3000";

export function BackofficeNav() {
  const pathname = usePathname();

  return (
    <nav aria-label="Backoffice navigation">
      <Link
        className={pathname === "/" ? "active" : undefined}
        href="/"
        aria-current={pathname === "/" ? "page" : undefined}
      >
        <span aria-hidden="true">⌁</span> Overview
      </Link>
      <Link
        className={pathname?.startsWith("/suppliers") ? "active" : undefined}
        href="/suppliers"
        aria-current={pathname?.startsWith("/suppliers") ? "page" : undefined}
      >
        <span aria-hidden="true">▣</span> Suppliers
      </Link>
      <Link
        className={
          pathname?.startsWith("/backoffice/inventory") ? "active" : undefined
        }
        href="/backoffice/inventory/products"
        aria-current={
          pathname?.startsWith("/backoffice/inventory") ? "page" : undefined
        }
      >
        <span aria-hidden="true">▤</span> Inventory
      </Link>
      <Link
        className={pathname?.startsWith("/telemetry") ? "active" : undefined}
        href="/telemetry"
        aria-current={pathname?.startsWith("/telemetry") ? "page" : undefined}
      >
        <span aria-hidden="true">◌</span> Telemetry
      </Link>
      <Link
        className={pathname?.startsWith("/reporting") ? "active" : undefined}
        href="/reporting"
        aria-current={pathname?.startsWith("/reporting") ? "page" : undefined}
      >
        <span aria-hidden="true">▦</span> Weekly report
      </Link>
      <Link
        className={pathname?.startsWith("/rfp") ? "active" : undefined}
        href="/rfp"
        aria-current={pathname?.startsWith("/rfp") ? "page" : undefined}
      >
        <span aria-hidden="true">✉</span> RFP intake
      </Link>
      <Link
        className={pathname?.startsWith("/knowledge") ? "active" : undefined}
        href="/knowledge"
        aria-current={pathname?.startsWith("/knowledge") ? "page" : undefined}
      >
        <span aria-hidden="true">?</span> Manuals
      </Link>
      <a href={INCIDENTS_URL}>
        <span aria-hidden="true">!</span> Incidents
      </a>
      <a href={TALENT_URL}>
        <span aria-hidden="true">☺</span> Talent tracker
      </a>
      <Link href="/#locations">
        <span aria-hidden="true">⌖</span> Locations
      </Link>
      <Link href="/#sales">
        <span aria-hidden="true">↗</span> Sales
      </Link>
      <Link href="/#waste">
        <span aria-hidden="true">△</span> Waste
      </Link>
      <Link href="/#people">
        <span aria-hidden="true">◎</span> People &amp; Talent
      </Link>
    </nav>
  );
}
