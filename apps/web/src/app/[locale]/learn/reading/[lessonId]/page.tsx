import Boundary from "@/components/learn/lesson-example-boundary";
export function generateStaticParams() { return [{ lessonId: "current" }]; }
export default function Route({ params }: { params: Promise<{ lessonId: string }> }) { return <Boundary params={params} />; }
