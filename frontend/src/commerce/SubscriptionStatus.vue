<template>
	<section
		class="commerce-checkout__content commerce-checkout__stack"
		aria-live="polite"
	>
		<h2>{{ __('Je abonnement') }}: {{ agreement.tier }}</h2>
		<p>
			€ {{ agreement.amount }} ·
			{{ agreement.period === 'annual' ? __('Jaarlijks') : __('Maandelijks') }}
		</p>
		<p v-if="agreement.is_fixture">
			{{
				__(
					'Dit is een gesimuleerd testabonnement. Er zijn geen incasso’s gepland.'
				)
			}}
		</p>
		<p v-if="!agreement.is_fixture || agreement.status !== 'Active'">
			{{ labels[agreement.status] }}
		</p>
		<a
			v-if="agreement.status === 'Pending' && resumeUrl"
			:href="safeUrl(resumeUrl)"
			class="underline"
			>{{ __('Ga verder met betalen') }}</a
		>
		<Button @click="$emit('refresh')">{{ __('Status vernieuwen') }}</Button>
		<Button
			v-if="['Active', 'Paid'].includes(agreement.status) && !confirming"
			@click="confirming = true"
			>{{ __('Verlenging stoppen') }}</Button
		>
		<template v-if="confirming">
			<p>
				{{
					__(
						'Wil je opzeggen? Je betaalde toegang blijft geldig tot het einde van de periode.'
					)
				}}
			</p>
			<Button @click="confirming = false">{{ __('Abonnement houden') }}</Button>
			<Button :disabled="cancel.loading" @click="stop">{{
				__('Ja, zeg op')
			}}</Button>
		</template>
		<p v-if="error" role="alert">
			{{
				__(
					'De opzegging is niet bevestigd. Controleer je status of neem contact op.'
				)
			}}
		</p>
	</section>
</template>
<script setup>
import { computed, ref } from 'vue'
import { safeUrl } from '@/utils/safeUrl'
import { safeActionUrl } from './access'
import { Button, createResource } from 'frappe-ui'
const props = defineProps(['agreement']),
	emit = defineEmits(['refresh'])
const resumeUrl = computed(() => safeActionUrl(props.agreement.checkout_url))
const labels = {
	Pending: __('We wachten op de eerste betaling.'),
	Paid: __(
		'Je eerste termijn is betaald. We wachten op de bevestiging van de verlenging.'
	),
	Active: __('Je abonnement wordt automatisch verlengd.'),
	Stopped: __('Je abonnement is opgezegd.'),
	Failed: __('De betaling is niet gelukt.'),
	Reversed: __('De eerste betaling is teruggedraaid.'),
}
const cancel = createResource({
	url: 'lms.lms_commerce.services.subscriptions.cancel',
})
const confirming = ref(false),
	error = ref(false)
async function stop() {
	try {
		await cancel.submit({ agreement: props.agreement.name })
		confirming.value = false
		emit('refresh')
	} catch {
		error.value = true
	}
}
</script>
