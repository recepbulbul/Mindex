-- Her test koşusunun C1 kararlarını referanslarla (a koşusu ve B çalışması 75b4ec85) karşılaştırır.
with runs as (
  select case when s.id = '75b4ec85-f39a-4747-86a0-6ab139e078e5' then 'B-calismasi'
              when s.id = '031d081b-8654-4735-b6c5-8bf4049e6135' then 'A-calismasi'
              else replace(s.name, 'repro72 ', '') end as run, e.id
  from experiments e join studies s on s.id = e.study_id
  where e.condition = 'C1' and (s.name like 'repro72%' or s.id in ('75b4ec85-f39a-4747-86a0-6ab139e078e5','031d081b-8654-4735-b6c5-8bf4049e6135'))
), d as (
  select r.run, ag.slug as agent, d.day, d.target_weights::text as w, d.rationale
  from runs r join experiment_agents ea on ea.experiment_id = r.id
  join agents ag on ag.id = ea.agent_id join decisions d on d.experiment_agent_id = ea.id
  where d.day <= '2025-12-31'
)
select x.run, ref.run as ref, x.agent, count(*) as gun,
       count(*) filter (where x.w = ref.w) as ayni_agirlik,
       count(*) filter (where x.w = ref.w and x.rationale is not distinct from ref.rationale) as ayni_metin,
       min(x.day) filter (where x.w <> ref.w) as ilk_fark
from d x join d ref on ref.agent = x.agent and ref.day = x.day and ref.run in ('a-kesintisiz', 'B-calismasi') and ref.run <> x.run
where x.run not in ('B-calismasi') and x.agent like 'llm%'
group by 1, 2, 3 order by 2, 1, 3;
