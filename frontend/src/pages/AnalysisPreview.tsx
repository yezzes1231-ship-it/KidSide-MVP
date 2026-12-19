import type { Activity, GeneratedReport } from '../types';
import { reportItems } from '../lib/content';
import { independentCharacters } from '../lib/characterCollection';
import Report from './Report';

type Props = { activity: Activity; data: GeneratedReport; navigate: (path: string) => void };

export default function AnalysisPreview({ activity, data, navigate }: Props) {
  const items = reportItems(activity);
  return <Report activity={{ ...activity, items }} navigate={navigate} independent={independentCharacters(activity)} report={{
    id: activity.id, activityId: activity.id, sample: false, ...data,
    performances: data.performances.slice(0, items.length).map((p, i) => ({ ...p, itemId: items[i].id })),
    followUpItemIds: data.followUp.flatMap(i => items[i] ? [items[i].id] : []),
  }} />;
}
