import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiGet, apiPatch } from '../../../lib/api';
import { queryKeys } from '../../../lib/api/queryKeys';
import { API_ROUTES } from '@careerline/shared';
import type {
  LearningPath,
  LearningPathItemUpdate,
  LearningPathSummary,
  LearningPathUpdate,
  LearningProgress,
} from '@careerline/shared';

export const learningQueries = {
  paths: () =>
    queryOptions({
      queryKey: queryKeys.learning.paths,
      queryFn: ({ signal }) => apiGet<LearningPathSummary[]>(API_ROUTES.learning.paths, { signal }),
    }),
  path: (pathId: number) =>
    queryOptions({
      queryKey: queryKeys.learning.path(pathId),
      queryFn: ({ signal }) => apiGet<LearningPath>(API_ROUTES.learning.path(pathId), { signal }),
    }),
  progress: (skillId: number) =>
    queryOptions({
      queryKey: queryKeys.learning.progress(skillId),
      queryFn: ({ signal }) =>
        apiGet<LearningProgress>(API_ROUTES.learning.progress, {
          signal,
          query: { skill_id: skillId },
        }),
    }),
};

// Both changes answer with the whole path: it replaces the cached one, and the list refreshes
const usePathChange = <T>(pathId: number, send: (body: T) => Promise<LearningPath>) => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSuccess: (path) => {
      client.setQueryData(queryKeys.learning.path(pathId), path);
      void client.invalidateQueries({ queryKey: queryKeys.learning.paths, exact: true });
      void client.invalidateQueries({ queryKey: queryKeys.learning.progress(path.skill_id) });
    },
  });
};

export const useSetItemDone = (pathId: number) =>
  usePathChange<{ itemId: number } & LearningPathItemUpdate>(pathId, ({ itemId, done }) =>
    apiPatch<LearningPath>(API_ROUTES.learning.item(pathId, itemId), { done }),
  );

export const useSetTarget = (pathId: number) =>
  usePathChange<LearningPathUpdate>(pathId, (body) =>
    apiPatch<LearningPath>(API_ROUTES.learning.path(pathId), body),
  );
