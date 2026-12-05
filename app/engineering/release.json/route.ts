import report from "@/data/evaluation/review-release.json";

export const dynamic = "force-static";

export function GET() {
  return Response.json(report);
}
