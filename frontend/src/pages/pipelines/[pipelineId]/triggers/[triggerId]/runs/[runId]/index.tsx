import { ArrowPathIcon } from '@heroicons/react/24/outline'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Button, Card, Title } from '@tremor/react'
import { ReactFlowProvider } from '@xyflow/react'
import { useNavigate, useParams } from 'react-router'
import { useEffect } from 'react'

import Breadcrumbs from '@/components/Breadcrumbs'
import LogViewer from '@/components/LogViewer'
import PageLayout from '@/components/PageLayout'
import { MANUAL_TRIGGER } from '@/constants'
import { getPipeline, getRun, rerunPipeline } from '@/repository'
import { socket } from '@/socket'
import { Trigger } from '@/types'
import DagViewer from '@/components/DagViewer'
import DagDetailsPanel from '@/components/DagDetailsPanel'
import ManualRunDialog from '@/components/ManualRunDialog'

const RunViewPage = () => {
  const navigate = useNavigate()
  const urlParams = useParams()
  const pipelineId = urlParams.pipelineId as string
  const triggerId = urlParams.triggerId as string
  const runId = parseInt(urlParams.runId as string)

  useEffect(() => {
    const onRunUpdate = async () => {
      await runQuery.refetch()
    }
    socket.on('run-update', onRunUpdate)

    return () => {
      socket.off('run-update', onRunUpdate)
    }
  }, [pipelineId])

  const pipelineQuery = useQuery(getPipeline(pipelineId))
  const runQuery = useQuery(getRun(pipelineId, triggerId, runId))

  const rerun = useMutation({
    mutationFn: () => rerunPipeline(runId),
    onSuccess(data) {
      navigate(
        `/pipelines/${data.pipeline_id}/triggers/${data.trigger_id}/runs/${data.id}`
      )
    },
  })

  if (pipelineQuery.isPending || runQuery.isPending) {
    return <div>Loading...</div>
  }

  if (pipelineQuery.isError) {
    return <div>Error loading the pipeline</div>
  }

  const pipeline = pipelineQuery.data
  const run = runQuery.data

  const isManualTrigger = triggerId === MANUAL_TRIGGER.id
  const trigger: Trigger | undefined = !isManualTrigger
    ? pipeline.triggers.find((trigger) => trigger.id === triggerId)
    : MANUAL_TRIGGER

  if (!run) {
    return <div>Run not found</div>
  }

  if (!trigger) {
    return <div>Trigger not found</div>
  }

  return (
    <PageLayout
      header={
        <div className="flex gap-4 items-start justify-between">
          <div>
            <Title>Run #{runId}</Title>
            <Breadcrumbs pipeline={pipeline} trigger={trigger} run={run} />
          </div>

          <div className="flex flex-col items-end gap-2">
            <div className="flex gap-2">
              <Button
                size="xs"
                color="indigo"
                icon={ArrowPathIcon}
                disabled={!pipeline.runnable || rerun.isPending}
                loading={rerun.isPending}
                onClick={() => rerun.mutate()}
              >
                Run again
              </Button>
              <ManualRunDialog pipeline={pipeline} trigger={trigger} />
            </div>
            {rerun.isError && (
              <p className="text-sm text-rose-600 dark:text-rose-400" role="alert">
                Could not repeat this run. Check the trigger and saved inputs.
              </p>
            )}
          </div>
        </div>
      }
    >
      <Card className="p-0 mt-6">
        <ReactFlowProvider>
          <div className="grid md:grid-cols-4">
            <DagViewer
              pipeline={pipeline}
              run={run}
              className="md:col-span-3"
            />

            <div className="p-3 size-full border-l dark:border-dark-tremor-border">
              <DagDetailsPanel pipeline={pipeline} run={run} />
            </div>
          </div>
        </ReactFlowProvider>
      </Card>

      <div className="mt-6">
        <Card className="p-0 overflow-hidden">
          <LogViewer pipeline={pipeline} run={run} />
        </Card>
      </div>
    </PageLayout>
  )
}

export default RunViewPage
