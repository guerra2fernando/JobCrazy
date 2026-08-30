"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Briefcase, Layers, HelpCircle, FileText, User, LogOut, Settings,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { auth } from "@/lib/api";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "Dashboard", icon: Layers },
  { href: "/jobs", label: "Jobs", icon: Briefcase },
  { href: "/applications", label: "Applications", icon: FileText },
  { href: "/review", label: "Review", icon: HelpCircle, accent: "amber" as const },
  { href: "/profile", label: "Profile", icon: User },
  { href: "/settings", label: "Settings", icon: Settings },
];

export default function NavBar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, setUser } = useAuth();

  async function handleLogout() {
    await auth.logout().catch(() => {});
    setUser(null);
    router.push("/login");
  }

  const initials = user?.full_name
    ? user.full_name.split(" ").map((n) => n[0]).join("").toUpperCase().slice(0, 2)
    : "?";

  return (
    <header className="border-b border-slate-800 bg-[#0c121e]/80 backdrop-blur sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <div className="p-2 bg-gradient-to-tr from-cyan-500 to-blue-600 rounded-xl shadow-lg shadow-cyan-500/20">
            <Briefcase className="w-6 h-6 text-white" />
          </div>
          <span className="font-bold text-xl tracking-tight bg-gradient-to-r from-white via-slate-200 to-cyan-400 bg-clip-text text-transparent">
            CareerAgent
          </span>
          <span className="px-2 py-0.5 text-xs font-semibold bg-cyan-950 text-cyan-400 border border-cyan-800 rounded-full hidden sm:inline">
            v1.0 OS
          </span>
        </div>

        <nav className="flex items-center space-x-1 text-sm font-medium">
          {NAV.map(({ href, label, icon: Icon, accent }) => (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-1.5 py-2 px-2 sm:px-3 rounded-lg transition-colors",
                pathname === href
                  ? accent === "amber"
                    ? "text-amber-400 bg-amber-500/10"
                    : "text-cyan-400 bg-cyan-500/10"
                  : accent === "amber"
                  ? "text-slate-300 hover:text-amber-400 hover:bg-slate-800/50"
                  : "text-slate-300 hover:text-cyan-400 hover:bg-slate-800/50"
              )}
            >
              <Icon className={cn("w-4 h-4 shrink-0", accent === "amber" && "text-amber-400")} />
              <span className="hidden md:inline">{label}</span>
            </Link>
          ))}

          {user && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button className="ml-2">
                  <Avatar className="w-8 h-8 cursor-pointer">
                    <AvatarFallback className="bg-cyan-900 text-cyan-300 text-xs font-bold">
                      {initials}
                    </AvatarFallback>
                  </Avatar>
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-48 bg-slate-900 border-slate-700 text-slate-100">
                <div className="px-3 py-2">
                  <p className="text-sm font-semibold">{user.full_name}</p>
                  <p className="text-xs text-slate-400 truncate">{user.email}</p>
                </div>
                <DropdownMenuSeparator className="bg-slate-700" />
                <DropdownMenuItem asChild>
                  <Link href="/profile" className="cursor-pointer">
                    <User className="w-4 h-4 mr-2" /> Profile
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem onClick={handleLogout} className="text-red-400 focus:text-red-300 cursor-pointer">
                  <LogOut className="w-4 h-4 mr-2" /> Sign out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </nav>
      </div>
    </header>
  );
}
