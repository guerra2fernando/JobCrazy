import "./globals.css";
import type { Metadata } from "next";
import { Geist } from "next/font/google";
import { cn } from "@/lib/utils";
import { AuthProvider } from "@/lib/auth-context";
import NavBar from "@/components/nav-bar";

const geist = Geist({ subsets: ["latin"], variable: "--font-sans" });

export const metadata: Metadata = {
  title: "CareerAgent - Autonomous Career Operating System",
  description: "Dual-Stage Fact-Checking Autonomous Job Search & Application OS",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={cn("font-sans", geist.variable)}>
      <body className="bg-[#090d16] text-slate-100 flex flex-col min-h-screen">
        <AuthProvider>
          <NavBar />
          <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
            {children}
          </main>
          <footer className="border-t border-slate-800 bg-[#0c121e] py-4 text-center text-xs text-slate-500">
            Dual-Stage Fact-Checking Active · Zero-Fabrication Safeguard Enforced
          </footer>
        </AuthProvider>
      </body>
    </html>
  );
}
