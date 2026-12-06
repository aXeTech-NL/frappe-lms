<template>
	<Button
		v-if="user?.data && settings.settings.data?.has_subscription_offers"
		:route="{ name: 'CommerceTiers' }"
		>{{ __('Bekijk abonnementen') }}</Button
	>
</template>
<script setup>
import { inject } from 'vue'
import { Button } from 'frappe-ui'
import { useSettings } from '@/stores/settings'
const user = inject('$user')
const settings = useSettings()
</script>
