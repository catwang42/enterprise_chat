import { QualiSightHeader } from '../components/QualiSightHeader';

export default function QualiSightFaqPage() {
  return (
    <div className="min-h-screen w-full bg-gray-50 dark:bg-gray-900 overflow-y-auto">
      <div className="w-full px-6 py-8">
        <QualiSightHeader />

        <div className="mb-6">
          <h1 className="text-xl font-bold text-gray-900 dark:text-white">
            FAQ
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            Common setup and access requirements before using QualiSight.
          </p>
        </div>

        <div className="rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 p-6 space-y-6">
          <section>
            <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100 mb-2">
              I cannot query data in QualiSight. What should I do?
            </h2>
            <p className="text-sm text-gray-700 dark:text-gray-300 leading-relaxed">
              Please apply for schema/table access in Porta first. QualiSight reads
              directly from warehouse sources, so missing permissions will cause
              data preview and analysis queries to fail.
            </p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100 mb-2">
              Which schemas and tables are used by each source?
            </h2>
            <ul className="list-disc pl-5 text-sm text-gray-700 dark:text-gray-300 space-y-1">
              <li>
                <code className="font-mono bg-gray-100 dark:bg-gray-700 px-1.5 py-0.5 rounded text-gray-800 dark:text-gray-200">
                  'CHAT' / 'FOOD_CHAT'
                </code>
                {' : '}
                <code className="font-mono bg-gray-100 dark:bg-gray-700 px-1.5 py-0.5 rounded text-gray-800 dark:text-gray-200">
                  comms_pa.f_bookings_interactions
                </code>
              </li>
              <li>
                <code className="font-mono bg-gray-100 dark:bg-gray-700 px-1.5 py-0.5 rounded text-gray-800 dark:text-gray-200">
                  Chat Replay
                </code>
                {' : '}
                <code className="font-mono bg-gray-100 dark:bg-gray-700 px-1.5 py-0.5 rounded text-gray-800 dark:text-gray-200">
                  comms_pa.f_bookings_interactions_verbose
                </code>
              </li>
              <li>
                <code className="font-mono bg-gray-100 dark:bg-gray-700 px-1.5 py-0.5 rounded text-gray-800 dark:text-gray-200">
                  PAX_FEEDBACK_FOR_MERCHANT / PAX_FEEDBACK / DAX_FEEDBACK
                </code>
                {' : '}
                <code className="font-mono bg-gray-100 dark:bg-gray-700 px-1.5 py-0.5 rounded text-gray-800 dark:text-gray-200">
                  ocd_adw.f_feedback
                </code>
               
              </li>
              <li>
                <code className="font-mono bg-gray-100 dark:bg-gray-700 px-1.5 py-0.5 rounded text-gray-800 dark:text-gray-200">
                  'SUPPORT_TICKETS' / 'FOOD_SUPPORT'
                </code>
                {' : '}
                <code className="font-mono bg-gray-100 dark:bg-gray-700 px-1.5 py-0.5 rounded text-gray-800 dark:text-gray-200">
                  gstf_analytics.gs_incidents
                </code>
              </li>
            </ul>
          </section>

          <section>
            <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100 mb-2">
              Maintainers
            </h2>
            <p className="text-sm text-gray-700 dark:text-gray-300">
              <code className="font-mono bg-gray-100 dark:bg-gray-700 px-1.5 py-0.5 rounded text-gray-800 dark:text-gray-200">
                yuyan.lin
              </code>
              {', '}
              <code className="font-mono bg-gray-100 dark:bg-gray-700 px-1.5 py-0.5 rounded text-gray-800 dark:text-gray-200">
                mingfei.li
              </code>
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
