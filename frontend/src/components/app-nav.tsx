"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const links = [
  { href: "/", label: "Executive Overview" },
  { href: "/orders", label: "Order & Logistics" },
  { href: "/operations", label: "Data Operations" },
  { href: "/decisions", label: "Decision Center" },
] as const;

function isCurrent(pathname: string, href: string): boolean {
  if (href === "/") {
    return pathname === "/";
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function AppNav() {
  const pathname = usePathname();

  return (
    <nav aria-label="Primary" className="flex flex-col sm:flex-row sm:items-center">
      <div className="flex flex-wrap">
        {links.map((link) => {
          const current = isCurrent(pathname, link.href);
          return (
            <Link
              key={link.href}
              href={link.href}
              aria-current={current ? "page" : undefined}
              className={`shrink-0 border-b-2 px-3 py-2 text-sm ${
                current
                  ? "border-foreground font-medium text-foreground"
                  : "border-transparent text-zinc-500 hover:text-foreground"
              }`}
            >
              {link.label}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
