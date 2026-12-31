import LessonExampleBoundary from "@/components/learn/lesson-example-boundary";
export function generateStaticParams() { return [{ lessonId: "current" }]; }
export default function ListeningLessonPage({ params }: { params: Promise<{ lessonId: string }> }) { return <LessonExampleBoundary params={params} />; }
