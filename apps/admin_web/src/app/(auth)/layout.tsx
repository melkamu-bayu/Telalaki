export default function AuthLayout({ children }: LayoutProps<"/">) {
  return <main className="flex flex-1 items-center justify-center bg-primary-container/40 p-6">{children}</main>;
}
