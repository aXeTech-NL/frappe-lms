<template>
	<fieldset class="commerce-checkout__stack" :disabled="start.loading">
		<legend>{{ __('Kies je betaalperiode') }}</legend>
		<label
			><input type="radio" v-model="period" value="monthly" />
			{{ __('Maandelijks') }} · € {{ prices.monthly }}</label
		>
		<label
			><input type="radio" v-model="period" value="annual" />
			{{ __('Jaarlijks vooruitbetalen') }} · € {{ prices.annual }}</label
		>
		<p v-if="Number(prices.saving) > 0">
			{{
				__(
					'Bij jaarbetaling bespaar je € {0} ten opzichte van twaalf maandbetalingen.',
				).format(prices.saving)
			}}
		</p>
		<p v-if="quote.loading" role="status">{{ __('Prijs ophalen…') }}</p>
		<template v-if="summary">
			<p>
				<strong>{{
					__('Je betaalt nu € {0} via iDEAL.').format(summary.amount)
				}}</strong>
			</p>
			<p>
				{{
					__(
						'Als je vandaag betaalt, begint de volgende periode op {0}. Opzeggen kan via Mijn toegang; je houdt toegang tot het einde van de betaalde periode.',
					).format(summary.next_date)
				}}
			</p>
			<p>
				{{ __('Testbetaling: dit abonnement geldt alleen op deze testsite.') }}
			</p>
			<label
				><input type="checkbox" v-model="terms" />
				{{ __('Ik ga akkoord met de') }}
				<a
					:href="summary.terms_url"
					target="_blank"
					rel="noopener noreferrer"
					class="underline"
					>{{ __('abonnementsvoorwaarden') }}</a
				>.</label
			>
			<label
				><input type="checkbox" v-model="debit" />
				{{ summary.consent_text }}</label
			>
			<Button
				variant="solid"
				:disabled="!terms || !debit || start.loading"
				@click="pay"
				>{{ __('Abonnement afsluiten en betalen') }}</Button
			>
		</template>
		<div v-if="error" role="alert">
			{{ error }}
			<Button @click="refresh">{{ __('Aanbod vernieuwen') }}</Button>
		</div>
	</fieldset>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import { Button, createResource } from 'frappe-ui'
const props = defineProps(['tier', 'prices'])
const base = 'lms.lms_commerce.services.subscriptions.'
const quote = createResource({ url: base + 'quote' })
const start = createResource({ url: base + 'start' })
const period = ref('monthly'),
	terms = ref(false),
	debit = ref(false),
	error = ref(''),
	data = ref(null)
const summary = computed(() =>
	data.value?.tier === props.tier && data.value?.period === period.value
		? data.value
		: null,
)
let sequence = 0
async function refresh() {
	const id = ++sequence
	terms.value = debit.value = false
	data.value = null
	error.value = ''
	try {
		const q = await quote.submit({ tier: props.tier, period: period.value })
		if (id === sequence) data.value = q
	} catch {
		if (id === sequence) error.value = __('Kan de actuele prijs niet ophalen.')
	}
}
watch([() => props.tier, period], refresh, { immediate: true, flush: 'sync' })
async function pay() {
	const q = summary.value
	if (!q || !terms.value || !debit.value || start.loading) return
	try {
		const result = await start.submit({
			tier: q.tier,
			period: q.period,
			quote_token: q.quote_token,
			accept_terms: true,
			accept_debit: true,
		})
		window.location.assign(result.checkout_url)
	} catch {
		data.value = null
		error.value = __(
			'Betalen is niet gestart of nog niet bevestigd. Controleer je aanvraag voordat je opnieuw probeert.',
		)
	}
}
</script>
